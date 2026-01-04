"""
Run monitoring module for GitHub Actions Telegram Bot.

Manages individual workflow run monitoring tasks and active runs state.
"""
import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Optional, Set
from asyncio import Task

from .config import Config
from .github_client import GitHubClient, WorkflowRun
from .telegram_notifier import TelegramNotifier
from .formatter import RunInfo, JobInfo

logger = logging.getLogger(__name__)


@dataclass
class ActiveRun:
    """
    Represents an actively monitored workflow run.
    
    Stores all information needed to track and update a run's status.
    """
    run_id: int
    message_id: int
    repo: str
    workflow: str
    branch: str
    html_url: str
    last_status: str = "in_progress"
    last_conclusion: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    
    def to_run_info(self, updated_at: Optional[str] = None) -> RunInfo:
        """Convert to RunInfo for message formatting."""
        return RunInfo(
            run_id=self.run_id,
            workflow=self.workflow,
            branch=self.branch,
            repo=self.repo,
            html_url=self.html_url,
            status=self.last_status,
            conclusion=self.last_conclusion,
            updated_at=updated_at
        )
    
    @classmethod
    def from_workflow_run(cls, run: WorkflowRun, message_id: int, repo: str) -> 'ActiveRun':
        """Create ActiveRun from WorkflowRun."""
        return cls(
            run_id=run.run_id,
            message_id=message_id,
            repo=repo,
            workflow=run.workflow_name,
            branch=run.head_branch,
            html_url=run.html_url,
            last_status=run.status,
            last_conclusion=run.conclusion
        )


class RunMonitor:
    """
    Manages monitoring of individual workflow runs.
    
    Creates asyncio tasks for each active run that poll for status updates.
    Handles cleanup when runs complete.
    """
    
    # Terminal statuses that indicate a run is complete
    TERMINAL_STATUSES = {"completed"}
    TERMINAL_CONCLUSIONS = {"success", "failure", "cancelled", "timed_out", "skipped"}
    
    # How long to remember completed runs (to avoid re-processing)
    COMPLETED_RUN_MEMORY = 100
    
    def __init__(
        self,
        gh_client: GitHubClient,
        notifier: TelegramNotifier,
        config: Config
    ):
        """
        Initialize run monitor.
        
        Args:
            gh_client: GitHub CLI client
            notifier: Telegram notifier
            config: Bot configuration
        """
        self.gh_client = gh_client
        self.notifier = notifier
        self.config = config
        
        # Active runs indexed by run_id
        self.active_runs: Dict[int, ActiveRun] = {}
        
        # Monitoring tasks indexed by run_id
        self.monitoring_tasks: Dict[int, Task] = {}
        
        # Recently completed run IDs (to avoid re-processing)
        self._completed_runs: Set[int] = set()
        
        # Lock for thread-safe access
        self._lock = asyncio.Lock()
        
        # Flag for shutdown
        self._shutting_down = False
        
        # Dynamic monitor interval (can be adjusted by rate limiter)
        self._monitor_interval = config.monitor_interval
    
    def update_interval(self, interval: int) -> None:
        """
        Update the monitor interval dynamically.
        
        Args:
            interval: New monitor interval in seconds
        """
        old_interval = self._monitor_interval
        self._monitor_interval = interval
        logger.debug(f"Monitor interval updated: {old_interval}s → {interval}s")
    
    @property
    def active_run_count(self) -> int:
        """Get the number of active runs."""
        return len(self.active_runs)
    
    def is_run_active(self, run_id: int) -> bool:
        """Check if a run is currently being monitored."""
        return run_id in self.active_runs
    
    def was_run_completed(self, run_id: int) -> bool:
        """Check if a run was recently completed (to avoid re-processing)."""
        return run_id in self._completed_runs
    
    def get_active_run(self, run_id: int) -> Optional[ActiveRun]:
        """Get an active run by ID."""
        return self.active_runs.get(run_id)
    
    async def start_monitoring(self, run: WorkflowRun, repo: str) -> Optional[int]:
        """
        Start monitoring a new workflow run.
        
        Args:
            run: Workflow run to monitor
            repo: Repository in "owner/repo" format
            
        Returns:
            Message ID if monitoring started, None if skipped
        """
        # First check without lock (fast path)
        if run.run_id in self.active_runs or run.run_id in self._completed_runs:
            logger.debug(f"Run {run.run_id} already monitored or completed (fast path)")
            return None
        
        async with self._lock:
            # Double-check after acquiring lock (prevent race condition)
            if run.run_id in self.active_runs:
                logger.debug(f"Run {run.run_id} already being monitored (after lock)")
                return None
            
            if run.run_id in self._completed_runs:
                logger.debug(f"Run {run.run_id} was recently completed, skipping (after lock)")
                return None
            
            # Check max active runs limit
            if len(self.active_runs) >= self.config.max_active_runs:
                logger.warning(f"Max active runs ({self.config.max_active_runs}) reached, skipping {run.run_id}")
                return None
            
            # Mark as active BEFORE releasing lock (prevent duplicate processing)
            # Use a placeholder until we get the real message_id
            placeholder_run = ActiveRun.from_workflow_run(run, -1, repo)
            self.active_runs[run.run_id] = placeholder_run
            logger.debug(f"Run {run.run_id} added to active_runs with placeholder")
        
        # Send notification outside lock (network I/O)
        run_info = RunInfo(
            run_id=run.run_id,
            workflow=run.workflow_name,
            branch=run.head_branch,
            repo=repo,
            html_url=run.html_url,
            status=run.status,
            conclusion=run.conclusion
        )
        
        try:
            message_id = await self.notifier.send_run_started(run_info)
        except Exception as e:
            logger.error(f"Failed to send notification for run {run.run_id}: {e}")
            # Remove placeholder on failure
            async with self._lock:
                self.active_runs.pop(run.run_id, None)
            return None
        
        # Update with real message_id and start monitoring
        async with self._lock:
            if run.run_id not in self.active_runs:
                # Was cleaned up while we were sending - shouldn't happen
                logger.warning(f"Run {run.run_id} was removed during notification")
                return None
            
            # Update message_id
            self.active_runs[run.run_id].message_id = message_id
            
            # Start monitoring task
            task = asyncio.create_task(self._monitor_run(run.run_id))
            self.monitoring_tasks[run.run_id] = task
        
        logger.info(f"Started monitoring run {run.run_id} ({run.workflow_name} on {run.head_branch})")
        return message_id
    
    async def _monitor_run(self, run_id: int) -> None:
        """
        Monitor a single run until completion.
        
        Args:
            run_id: The run ID to monitor
        """
        completed = False
        last_jobs_str = ""  # Track job changes
        
        try:
            while not self._shutting_down and not completed:
                active_run = self.active_runs.get(run_id)
                if not active_run:
                    logger.warning(f"Run {run_id} not found in active runs")
                    break
                
                # Get current status
                try:
                    status = await self.gh_client.get_run_status(active_run.repo, run_id)
                except Exception as e:
                    logger.error(f"Failed to get status for run {run_id}: {e}")
                    await asyncio.sleep(self.config.monitor_interval)
                    continue
                
                if not status:
                    logger.warning(f"No status returned for run {run_id}")
                    await asyncio.sleep(self.config.monitor_interval)
                    continue
                
                # Get jobs for this run
                jobs = []
                try:
                    workflow_jobs = await self.gh_client.get_run_jobs(active_run.repo, run_id)
                    jobs = [JobInfo(name=j.name, status=j.status, conclusion=j.conclusion) 
                            for j in workflow_jobs]
                except Exception as e:
                    logger.warning(f"Failed to get jobs for run {run_id}: {e}")
                
                # Create string representation of jobs to detect changes
                current_jobs_str = str([(j.name, j.status, j.conclusion) for j in jobs])
                
                # Check if status or jobs changed
                status_changed = (
                    status.status != active_run.last_status or
                    status.conclusion != active_run.last_conclusion
                )
                jobs_changed = current_jobs_str != last_jobs_str
                
                # Check if completed
                is_completed = self._is_run_completed(status)
                
                if status_changed or jobs_changed or is_completed:
                    # Update active run
                    active_run.last_status = status.status
                    active_run.last_conclusion = status.conclusion
                    last_jobs_str = current_jobs_str
                    
                    # Update Telegram message
                    run_info = active_run.to_run_info(status.updated_at)
                    run_info.jobs = jobs
                    
                    try:
                        if is_completed:
                            await self.notifier.send_run_completed(active_run.message_id, run_info)
                            logger.info(f"Run {run_id} completed: {status.conclusion}")
                            completed = True
                        else:
                            await self.notifier.update_run_status(active_run.message_id, run_info)
                            logger.debug(f"Updated run {run_id}: {status.status}")
                    except Exception as e:
                        logger.error(f"Failed to update message for run {run_id}: {e}")
                
                # Only sleep if not completed
                if not completed:
                    await asyncio.sleep(self._monitor_interval)
                
        except asyncio.CancelledError:
            logger.info(f"Monitoring task for run {run_id} cancelled")
            raise
        except Exception as e:
            logger.error(f"Error monitoring run {run_id}: {e}")
        finally:
            # Always cleanup when exiting
            await self._cleanup_run(run_id)
    
    def _is_run_completed(self, run: WorkflowRun) -> bool:
        """Check if a run has completed."""
        return (
            run.status in self.TERMINAL_STATUSES and
            run.conclusion in self.TERMINAL_CONCLUSIONS
        )
    
    async def _cleanup_run(self, run_id: int) -> None:
        """Remove a run from active monitoring."""
        async with self._lock:
            if run_id in self.active_runs:
                del self.active_runs[run_id]
                logger.debug(f"Removed run {run_id} from active runs")
            
            if run_id in self.monitoring_tasks:
                del self.monitoring_tasks[run_id]
            
            # Remember this run was completed
            self._completed_runs.add(run_id)
            
            # Limit memory of completed runs
            if len(self._completed_runs) > self.COMPLETED_RUN_MEMORY:
                # Remove oldest entries (convert to list, remove first items)
                excess = len(self._completed_runs) - self.COMPLETED_RUN_MEMORY
                completed_list = list(self._completed_runs)
                for i in range(excess):
                    self._completed_runs.discard(completed_list[i])
    
    async def stop_all(self) -> None:
        """Stop all monitoring tasks gracefully."""
        self._shutting_down = True
        
        # Cancel all monitoring tasks
        tasks = list(self.monitoring_tasks.values())
        for task in tasks:
            task.cancel()
        
        # Wait for all tasks to complete
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        
        # Clear state
        async with self._lock:
            self.active_runs.clear()
            self.monitoring_tasks.clear()
        
        logger.info("All monitoring tasks stopped")
    
    def get_active_run_ids(self) -> Set[int]:
        """Get set of all active run IDs."""
        return set(self.active_runs.keys())

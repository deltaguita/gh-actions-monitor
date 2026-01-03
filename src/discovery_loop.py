"""
Discovery loop module for GitHub Actions Telegram Bot.

Polls configured repositories for new in-progress workflow runs.
"""
import asyncio
import logging
from typing import Set

from .config import Config
from .github_client import GitHubClient
from .run_monitor import RunMonitor
from .telegram_notifier import TelegramNotifier

logger = logging.getLogger(__name__)


class DiscoveryLoop:
    """
    Main discovery loop that polls repositories for new workflow runs.
    
    Runs every discovery_interval seconds (default 10s) and checks each
    configured repository for in-progress runs triggered by the configured user.
    """
    
    def __init__(
        self,
        gh_client: GitHubClient,
        run_monitor: RunMonitor,
        notifier: TelegramNotifier,
        config: Config
    ):
        """
        Initialize discovery loop.
        
        Args:
            gh_client: GitHub CLI client
            run_monitor: Run monitor for tracking active runs
            notifier: Telegram notifier (unused directly, passed to run_monitor)
            config: Bot configuration
        """
        self.gh_client = gh_client
        self.run_monitor = run_monitor
        self.notifier = notifier
        self.config = config
        
        self._running = False
        self._task = None
    
    async def start(self) -> None:
        """Start the discovery loop."""
        if self._running:
            logger.warning("Discovery loop already running")
            return
        
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info(f"Discovery loop started (interval: {self.config.discovery_interval}s)")
    
    async def stop(self) -> None:
        """Stop the discovery loop."""
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        
        logger.info("Discovery loop stopped")
    
    async def _run_loop(self) -> None:
        """Main loop that runs discovery cycles."""
        try:
            while self._running:
                await self._discovery_cycle()
                await asyncio.sleep(self.config.discovery_interval)
        except asyncio.CancelledError:
            logger.info("Discovery loop cancelled")
            raise
        except Exception as e:
            logger.error(f"Discovery loop error: {e}")
            raise
    
    async def _discovery_cycle(self) -> None:
        """
        Execute a single discovery cycle.
        
        Checks each configured repository for in-progress runs.
        """
        logger.debug(f"Starting discovery cycle for {len(self.config.repos)} repos")
        
        # Track runs we've already tried to process in this cycle
        processed_in_cycle: Set[int] = set()
        
        new_runs_found = 0
        
        for repo in self.config.repos:
            try:
                runs = await self.gh_client.list_in_progress_runs(repo)
                
                for run in runs:
                    # Skip if already processed in this cycle
                    if run.run_id in processed_in_cycle:
                        continue
                    processed_in_cycle.add(run.run_id)
                    
                    # Skip if already monitoring (check current state)
                    if self.run_monitor.is_run_active(run.run_id):
                        continue
                    
                    # Start monitoring new run
                    message_id = await self.run_monitor.start_monitoring(run, repo)
                    
                    if message_id:
                        new_runs_found += 1
                        
            except Exception as e:
                logger.error(f"Error discovering runs for {repo}: {e}")
                continue
            
            # Small delay between repos to avoid burst requests
            await asyncio.sleep(0.5)
        
        if new_runs_found > 0:
            logger.info(f"Discovery cycle found {new_runs_found} new runs")
        else:
            logger.debug("Discovery cycle complete, no new runs")
    
    @property
    def is_running(self) -> bool:
        """Check if the discovery loop is running."""
        return self._running

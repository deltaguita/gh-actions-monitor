"""
GitHub CLI client module for GitHub Actions Telegram Bot.

Wraps gh CLI commands to query GitHub Actions workflow runs.

Commands used:
- gh api repos/{owner}/{repo}/actions/runs?status=in_progress
- gh api repos/{owner}/{repo}/actions/runs/{run_id}

Requires:
- gh CLI installed and authenticated
- GITHUB_TOKEN environment variable set
"""
import asyncio
import json
import logging
import os
import time
from typing import List, Dict, Any, Optional, Tuple, Callable
from dataclasses import dataclass, field

from .backoff import ExponentialBackoff

logger = logging.getLogger(__name__)


@dataclass
class RateLimitInfo:
    """GitHub API rate limit information."""
    limit: int = 5000
    remaining: int = 5000
    reset_time: int = 0  # Unix timestamp
    used: int = 0
    
    @property
    def usage_percent(self) -> float:
        """Calculate usage percentage."""
        if self.limit == 0:
            return 0.0
        return ((self.limit - self.remaining) / self.limit) * 100
    
    @property
    def seconds_until_reset(self) -> int:
        """Seconds until rate limit resets."""
        return max(0, self.reset_time - int(time.time()))
    
    def is_critical(self, threshold: float = 90.0) -> bool:
        """Check if usage is above critical threshold."""
        return self.usage_percent >= threshold
    
    def is_warning(self, threshold: float = 70.0) -> bool:
        """Check if usage is above warning threshold."""
        return self.usage_percent >= threshold


class AdaptiveRateLimiter:
    """
    Adaptive rate limiter that adjusts polling intervals based on API usage.
    
    Thresholds:
    - < 50%: Use fast intervals (discovery: 10s, monitor: 5s)
    - 50-70%: Use normal intervals (discovery: 30s, monitor: 10s)
    - 70-90%: Use slow intervals (discovery: 60s, monitor: 20s)
    - > 90%: Use minimal intervals (discovery: 120s, monitor: 30s)
    """
    
    # Interval presets: (discovery_interval, monitor_interval)
    # Optimized for 10 repos with multiple workflows per push (5+)
    FAST = (60, 8)      # idle: 600/hr, +5 runs: 2,100/hr (42%)
    NORMAL = (90, 12)   # idle: 400/hr, +5 runs: 1,400/hr (28%)
    SLOW = (120, 20)    # idle: 300/hr, +5 runs: 900/hr (18%)
    MINIMAL = (180, 30) # idle: 200/hr, +5 runs: 560/hr (11%)
    
    def __init__(
        self,
        on_interval_change: Optional[Callable[[int, int], None]] = None
    ):
        """
        Initialize adaptive rate limiter.
        
        Args:
            on_interval_change: Callback when intervals change (discovery, monitor)
        """
        self.rate_limit = RateLimitInfo()
        self.current_intervals = self.NORMAL
        self.on_interval_change = on_interval_change
        self._last_check_time = 0
        self._check_interval = 60  # Check rate limit every 60 seconds
    
    def update_from_headers(self, headers: Dict[str, str]) -> None:
        """
        Update rate limit info from API response headers.
        
        Args:
            headers: Response headers containing rate limit info
        """
        try:
            self.rate_limit = RateLimitInfo(
                limit=int(headers.get("x-ratelimit-limit", 5000)),
                remaining=int(headers.get("x-ratelimit-remaining", 5000)),
                reset_time=int(headers.get("x-ratelimit-reset", 0)),
                used=int(headers.get("x-ratelimit-used", 0))
            )
            self._adjust_intervals()
        except (ValueError, TypeError) as e:
            logger.warning(f"Failed to parse rate limit headers: {e}")
    
    def update_from_api_response(self, data: Dict[str, Any]) -> None:
        """
        Update rate limit info from gh api rate_limit response.
        
        Args:
            data: Response from gh api rate_limit
        """
        try:
            core = data.get("resources", {}).get("core", {})
            self.rate_limit = RateLimitInfo(
                limit=core.get("limit", 5000),
                remaining=core.get("remaining", 5000),
                reset_time=core.get("reset", 0),
                used=core.get("used", 0)
            )
            self._adjust_intervals()
        except (ValueError, TypeError, KeyError) as e:
            logger.warning(f"Failed to parse rate limit response: {e}")
    
    def _adjust_intervals(self) -> None:
        """Adjust polling intervals based on current rate limit usage."""
        usage = self.rate_limit.usage_percent
        old_intervals = self.current_intervals
        
        if usage < 50:
            self.current_intervals = self.FAST
            level = "FAST"
        elif usage < 70:
            self.current_intervals = self.NORMAL
            level = "NORMAL"
        elif usage < 90:
            self.current_intervals = self.SLOW
            level = "SLOW"
        else:
            self.current_intervals = self.MINIMAL
            level = "MINIMAL"
        
        if old_intervals != self.current_intervals:
            logger.info(
                f"Rate limit {usage:.1f}% - switching to {level} mode "
                f"(discovery: {self.current_intervals[0]}s, monitor: {self.current_intervals[1]}s)"
            )
            if self.on_interval_change:
                self.on_interval_change(*self.current_intervals)
    
    def should_check_rate_limit(self) -> bool:
        """Check if it's time to query rate limit status."""
        now = time.time()
        if now - self._last_check_time >= self._check_interval:
            self._last_check_time = now
            return True
        return False
    
    @property
    def discovery_interval(self) -> int:
        """Current discovery interval in seconds."""
        return self.current_intervals[0]
    
    @property
    def monitor_interval(self) -> int:
        """Current monitor interval in seconds."""
        return self.current_intervals[1]
    
    def get_status_message(self) -> str:
        """Get human-readable rate limit status."""
        rl = self.rate_limit
        return (
            f"API Rate Limit: {rl.remaining}/{rl.limit} "
            f"({rl.usage_percent:.1f}% used, resets in {rl.seconds_until_reset}s)"
        )


class GitHubClientError(Exception):
    """Raised when GitHub CLI command fails."""
    pass


class GitHubAuthError(GitHubClientError):
    """Raised when GitHub authentication fails."""
    pass


@dataclass
class WorkflowJob:
    """Represents a job within a workflow run."""
    job_id: int
    name: str
    status: str
    conclusion: Optional[str]
    
    @classmethod
    def from_api_response(cls, data: Dict[str, Any]) -> 'WorkflowJob':
        """Create WorkflowJob from GitHub API response."""
        return cls(
            job_id=data.get("id", 0),
            name=data.get("name", "Unknown"),
            status=data.get("status", "unknown"),
            conclusion=data.get("conclusion")
        )


@dataclass
class WorkflowRun:
    """Represents a GitHub Actions workflow run."""
    run_id: int
    workflow_name: str
    display_title: str
    head_branch: str
    status: str
    conclusion: Optional[str]
    html_url: str
    triggering_actor: str
    updated_at: Optional[str] = None
    
    @classmethod
    def from_api_response(cls, data: Dict[str, Any]) -> 'WorkflowRun':
        """Create WorkflowRun from GitHub API response."""
        # Handle triggering_actor which can be dict or None
        actor = data.get("triggering_actor") or data.get("actor") or {}
        actor_login = actor.get("login", "") if isinstance(actor, dict) else ""
        
        return cls(
            run_id=data.get("id", 0),
            workflow_name=data.get("name", "Unknown"),
            display_title=data.get("display_title", ""),
            head_branch=data.get("head_branch", "unknown"),
            status=data.get("status", "unknown"),
            conclusion=data.get("conclusion"),
            html_url=data.get("html_url", ""),
            triggering_actor=actor_login,
            updated_at=data.get("updated_at")
        )


class GitHubClient:
    """
    Client for interacting with GitHub Actions via gh CLI (using GitHub API).
    
    Implements exponential backoff for transient errors and adaptive rate limiting.
    """
    
    def __init__(self, github_token: str, github_username: str, test_mode: bool = False):
        """
        Initialize GitHub client.
        
        Args:
            github_token: GitHub Personal Access Token
            github_username: GitHub username to filter runs by
            test_mode: If True, use mock responses instead of real CLI
        """
        self.github_token = github_token
        self.github_username = github_username
        self.test_mode = test_mode
        self.backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        self.rate_limiter = AdaptiveRateLimiter()
        
        # Set environment for gh CLI
        self._env = os.environ.copy()
        self._env["GH_TOKEN"] = github_token
    
    async def check_rate_limit(self) -> RateLimitInfo:
        """
        Check current GitHub API rate limit status.
        
        Returns:
            RateLimitInfo with current usage
        """
        if self.test_mode:
            return self.rate_limiter.rate_limit
        
        try:
            args = ["gh", "api", "rate_limit"]
            result = await self._execute_command(args, max_retries=1)
            data = json.loads(result)
            self.rate_limiter.update_from_api_response(data)
            logger.debug(self.rate_limiter.get_status_message())
        except Exception as e:
            logger.warning(f"Failed to check rate limit: {e}")
        
        return self.rate_limiter.rate_limit
    
    async def list_in_progress_runs(self, repo: str) -> List[WorkflowRun]:
        """
        List in-progress workflow runs for a repository.
        
        Args:
            repo: Repository in "owner/repo" format
            
        Returns:
            List of WorkflowRun objects triggered by the configured user
        """
        if self.test_mode:
            return self._mock_list_runs(repo)
        
        # Use gh api to get runs with triggering_actor
        args = [
            "gh", "api",
            f"repos/{repo}/actions/runs?status=in_progress&per_page=20",
            "--jq", ".workflow_runs"
        ]
        
        try:
            result = await self._execute_command(args)
            runs = json.loads(result) if result.strip() else []
            
            # Filter by triggering actor
            filtered_runs = []
            for run in runs:
                workflow_run = WorkflowRun.from_api_response(run)
                if workflow_run.triggering_actor == self.github_username:
                    filtered_runs.append(workflow_run)
            
            logger.debug(f"Found {len(filtered_runs)} in-progress runs for {repo} by {self.github_username}")
            return filtered_runs
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse API response: {e}")
            return []
    
    async def get_run_status(self, repo: str, run_id: int) -> Optional[WorkflowRun]:
        """
        Get detailed status of a specific workflow run.
        
        Args:
            repo: Repository in "owner/repo" format
            run_id: The workflow run ID
            
        Returns:
            WorkflowRun object or None if not found
        """
        if self.test_mode:
            return self._mock_get_run(repo, run_id)
        
        # Use gh api to get run details
        args = [
            "gh", "api",
            f"repos/{repo}/actions/runs/{run_id}"
        ]
        
        try:
            result = await self._execute_command(args)
            data = json.loads(result)
            return WorkflowRun.from_api_response(data)
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse API response: {e}")
            return None
    
    async def get_run_jobs(self, repo: str, run_id: int) -> List[WorkflowJob]:
        """
        Get jobs for a specific workflow run.
        
        Args:
            repo: Repository in "owner/repo" format
            run_id: The workflow run ID
            
        Returns:
            List of WorkflowJob objects
        """
        if self.test_mode:
            return self._mock_get_jobs(repo, run_id)
        
        args = [
            "gh", "api",
            f"repos/{repo}/actions/runs/{run_id}/jobs",
            "--jq", ".jobs"
        ]
        
        try:
            result = await self._execute_command(args)
            jobs_data = json.loads(result) if result.strip() else []
            return [WorkflowJob.from_api_response(job) for job in jobs_data]
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse jobs API response: {e}")
            return []
    
    async def _execute_command(self, args: List[str], max_retries: int = 3) -> str:
        """
        Execute a gh CLI command with retry logic.
        
        Args:
            args: Command arguments
            max_retries: Maximum number of retry attempts
            
        Returns:
            Command stdout output
            
        Raises:
            GitHubClientError: If command fails after all retries
            GitHubAuthError: If authentication fails
        """
        last_error = None
        
        for attempt in range(max_retries):
            try:
                process = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    env=self._env
                )
                
                stdout, stderr = await process.communicate()
                
                if process.returncode == 0:
                    self.backoff.reset()
                    return stdout.decode('utf-8')
                
                error_msg = stderr.decode('utf-8')
                
                # Check for auth errors
                if "authentication" in error_msg.lower() or "unauthorized" in error_msg.lower():
                    raise GitHubAuthError(f"GitHub authentication failed: {error_msg}")
                
                last_error = GitHubClientError(f"gh command failed: {error_msg}")
                logger.warning(f"gh command failed (attempt {attempt + 1}/{max_retries}): {error_msg}")
                
            except FileNotFoundError:
                raise GitHubClientError("gh CLI not found. Please install GitHub CLI.")
            
            except GitHubAuthError:
                raise
            
            except Exception as e:
                last_error = GitHubClientError(f"Unexpected error: {e}")
                logger.warning(f"Unexpected error (attempt {attempt + 1}/{max_retries}): {e}")
            
            # Wait before retry
            if attempt < max_retries - 1:
                delay = self.backoff.next_delay()
                logger.info(f"Retrying in {delay}s...")
                await asyncio.sleep(delay)
        
        raise last_error or GitHubClientError("Command failed after all retries")
    
    def _mock_list_runs(self, repo: str) -> List[WorkflowRun]:
        """
        Return mock data for testing.
        
        Simulates discovering new in-progress runs.
        Uses internal state to cycle through different scenarios.
        """
        if not hasattr(self, '_mock_state'):
            self._mock_state = {'call_count': 0, 'runs': {}}
        
        self._mock_state['call_count'] += 1
        call_count = self._mock_state['call_count']
        
        # Simulate different scenarios based on call count
        if call_count == 1:
            # First call: discover a new run
            run = WorkflowRun(
                run_id=12345678,
                workflow_name="CI",
                display_title="Test CI Run",
                head_branch="main",
                status="in_progress",
                conclusion=None,
                html_url=f"https://github.com/{repo}/actions/runs/12345678",
                triggering_actor=self.github_username
            )
            self._mock_state['runs'][12345678] = {'status': 'in_progress', 'progress': 0}
            logger.info(f"[MOCK] Discovered new run 12345678 in {repo}")
            return [run]
        
        elif call_count == 3:
            # Third call: discover another run
            run = WorkflowRun(
                run_id=12345679,
                workflow_name="Deploy",
                display_title="Deploy to Production",
                head_branch="release/v1.0",
                status="in_progress",
                conclusion=None,
                html_url=f"https://github.com/{repo}/actions/runs/12345679",
                triggering_actor=self.github_username
            )
            self._mock_state['runs'][12345679] = {'status': 'in_progress', 'progress': 0}
            logger.info(f"[MOCK] Discovered new run 12345679 in {repo}")
            return [run]
        
        # Return empty for other calls (runs already being monitored)
        return []
    
    def _mock_get_run(self, repo: str, run_id: int) -> WorkflowRun:
        """
        Return mock data for testing.
        
        Simulates run progression: in_progress -> completed
        """
        if not hasattr(self, '_mock_state'):
            self._mock_state = {'call_count': 0, 'runs': {}}
        
        # Get or create run state
        if run_id not in self._mock_state['runs']:
            self._mock_state['runs'][run_id] = {'status': 'in_progress', 'progress': 0}
        
        run_state = self._mock_state['runs'][run_id]
        run_state['progress'] += 1
        
        # Determine workflow name based on run_id
        workflow_name = "CI" if run_id == 12345678 else "Deploy"
        display_title = "Test CI Run" if run_id == 12345678 else "Deploy to Production"
        head_branch = "main" if run_id == 12345678 else "release/v1.0"
        
        # Simulate progression
        if run_state['progress'] >= 3:
            # Complete after 3 status checks
            status = "completed"
            # Alternate between success and failure for variety
            conclusion = "success" if run_id % 2 == 0 else "failure"
            logger.info(f"[MOCK] Run {run_id} completed with {conclusion}")
        else:
            status = "in_progress"
            conclusion = None
            logger.debug(f"[MOCK] Run {run_id} still in progress ({run_state['progress']}/3)")
        
        return WorkflowRun(
            run_id=run_id,
            workflow_name=workflow_name,
            display_title=display_title,
            head_branch=head_branch,
            status=status,
            conclusion=conclusion,
            html_url=f"https://github.com/{repo}/actions/runs/{run_id}",
            triggering_actor=self.github_username,
            updated_at="2024-01-15T10:30:00Z"
        )
    
    def _mock_get_jobs(self, repo: str, run_id: int) -> List[WorkflowJob]:
        """
        Return mock job data for testing.
        
        Simulates job progression within a run.
        """
        if not hasattr(self, '_mock_state'):
            self._mock_state = {'call_count': 0, 'runs': {}}
        
        run_state = self._mock_state['runs'].get(run_id, {'progress': 1})
        progress = run_state.get('progress', 1)
        
        # Define mock jobs based on run_id
        if run_id == 12345678:
            # CI workflow jobs
            jobs = [
                WorkflowJob(job_id=1, name="prepare", status="completed", conclusion="success"),
                WorkflowJob(job_id=2, name="test", status="completed" if progress >= 2 else "in_progress", 
                           conclusion="success" if progress >= 2 else None),
                WorkflowJob(job_id=3, name="build", status="completed" if progress >= 3 else ("in_progress" if progress >= 2 else "queued"),
                           conclusion="success" if progress >= 3 else None),
            ]
        else:
            # Deploy workflow jobs
            jobs = [
                WorkflowJob(job_id=10, name="prepare", status="completed", conclusion="success"),
                WorkflowJob(job_id=11, name="test", status="completed", conclusion="success"),
                WorkflowJob(job_id=12, name="update-exchange-rate", status="completed" if progress >= 2 else "in_progress",
                           conclusion="success" if progress >= 2 else None),
                WorkflowJob(job_id=13, name="track (0, レキ FX)", status="completed" if progress >= 3 else ("in_progress" if progress >= 2 else "queued"),
                           conclusion="success" if progress >= 3 else None),
                WorkflowJob(job_id=14, name="track (1, Product A)", status="completed" if progress >= 3 else "queued",
                           conclusion="success" if progress >= 3 else None),
            ]
        
        logger.debug(f"[MOCK] Returning {len(jobs)} jobs for run {run_id}")
        return jobs
    
    @staticmethod
    def filter_runs_by_user(runs: List[Dict[str, Any]], username: str) -> List[Dict[str, Any]]:
        """
        Filter workflow runs by triggering actor.
        
        This is a pure function for testing purposes.
        
        Args:
            runs: List of run dictionaries from gh CLI
            username: GitHub username to filter by
            
        Returns:
            Filtered list of runs
        """
        return [
            run for run in runs
            if run.get("triggeringActor", {}).get("login") == username
        ]

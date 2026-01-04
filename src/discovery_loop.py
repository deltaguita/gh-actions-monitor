"""
Discovery loop module for GitHub Actions Telegram Bot.

Polls configured repositories for new in-progress workflow runs.
Supports adaptive rate limiting based on GitHub API usage.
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
    
    Runs every discovery_interval seconds and checks each configured repository
    for in-progress runs triggered by the configured user.
    
    Supports adaptive rate limiting - intervals automatically adjust based on
    GitHub API usage to avoid hitting rate limits.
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
        
        # Dynamic intervals (can be adjusted by rate limiter)
        self._discovery_interval = config.discovery_interval
        self._monitor_interval = config.monitor_interval
        
        # Set up callback for interval changes
        self.gh_client.rate_limiter.on_interval_change = self._on_interval_change
    
    def _on_interval_change(self, discovery: int, monitor: int) -> None:
        """
        Callback when rate limiter adjusts intervals.
        
        Args:
            discovery: New discovery interval in seconds
            monitor: New monitor interval in seconds
        """
        old_discovery = self._discovery_interval
        old_monitor = self._monitor_interval
        
        self._discovery_interval = discovery
        self._monitor_interval = monitor
        
        # Update run monitor's interval
        self.run_monitor.update_interval(monitor)
        
        logger.info(
            f"Intervals adjusted: discovery {old_discovery}s→{discovery}s, "
            f"monitor {old_monitor}s→{monitor}s"
        )
    
    async def start(self) -> None:
        """Start the discovery loop."""
        if self._running:
            logger.warning("Discovery loop already running")
            return
        
        self._running = True
        
        # Initial rate limit check
        await self.gh_client.check_rate_limit()
        rate_info = self.gh_client.rate_limiter.rate_limit
        logger.info(f"Initial {self.gh_client.rate_limiter.get_status_message()}")
        
        self._task = asyncio.create_task(self._run_loop())
        logger.info(f"Discovery loop started (interval: {self._discovery_interval}s)")
    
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
                # Periodically check rate limit
                if self.gh_client.rate_limiter.should_check_rate_limit():
                    await self.gh_client.check_rate_limit()
                    
                    # Log warning if approaching limit
                    rate_info = self.gh_client.rate_limiter.rate_limit
                    if rate_info.is_critical():
                        logger.warning(
                            f"⚠️ Rate limit critical! {rate_info.remaining}/{rate_info.limit} "
                            f"remaining, resets in {rate_info.seconds_until_reset}s"
                        )
                    elif rate_info.is_warning():
                        logger.warning(
                            f"Rate limit warning: {rate_info.remaining}/{rate_info.limit} remaining"
                        )
                
                await self._discovery_cycle()
                await asyncio.sleep(self._discovery_interval)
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
    
    @property
    def current_intervals(self) -> tuple:
        """Get current (discovery, monitor) intervals."""
        return (self._discovery_interval, self._monitor_interval)

"""
Main bot module for GitHub Actions Telegram Bot.

Coordinates all components and handles lifecycle management.
"""
import asyncio
import logging
import signal
from typing import Optional

from .config import Config
from .github_client import GitHubClient
from .telegram_notifier import TelegramNotifier
from .run_monitor import RunMonitor
from .discovery_loop import DiscoveryLoop

logger = logging.getLogger(__name__)


class GHActionsBot:
    """
    Main bot class that coordinates all components.
    
    Handles:
    - Component initialization
    - Signal handling for graceful shutdown
    - Main run loop
    """
    
    def __init__(self, config: Config, test_mode: bool = False):
        """
        Initialize the bot with configuration.
        
        Args:
            config: Bot configuration
            test_mode: If True, use mock responses
        """
        self.config = config
        self.test_mode = test_mode
        
        # Initialize components
        self.gh_client = GitHubClient(
            github_token=config.github_token,
            github_username=config.github_username,
            test_mode=test_mode
        )
        
        self.notifier = TelegramNotifier(
            bot_token=config.bot_token,
            chat_id=config.chat_id,
            test_mode=test_mode
        )
        
        self.run_monitor = RunMonitor(
            gh_client=self.gh_client,
            notifier=self.notifier,
            config=config
        )
        
        self.discovery_loop = DiscoveryLoop(
            gh_client=self.gh_client,
            run_monitor=self.run_monitor,
            notifier=self.notifier,
            config=config
        )
        
        self._shutdown_event = asyncio.Event()
        self._running = False
    
    async def run(self) -> None:
        """
        Run the bot.
        
        Starts the discovery loop and waits for shutdown signal.
        """
        logger.info("Starting GitHub Actions Telegram Bot")
        logger.info(f"Monitoring {len(self.config.repos)} repositories for user {self.config.github_username}")
        
        if self.test_mode:
            logger.info("Running in TEST MODE - using mock responses")
        
        self._running = True
        
        # Setup signal handlers
        self._setup_signal_handlers()
        
        try:
            # Start discovery loop
            await self.discovery_loop.start()
            
            # Wait for shutdown signal
            await self._shutdown_event.wait()
            
        except Exception as e:
            logger.error(f"Bot error: {e}")
            raise
        finally:
            await self.shutdown()
    
    async def shutdown(self) -> None:
        """Perform graceful shutdown."""
        if not self._running:
            return
        
        logger.info("Shutting down...")
        self._running = False
        
        # Stop discovery loop
        await self.discovery_loop.stop()
        
        # Stop all monitoring tasks
        await self.run_monitor.stop_all()
        
        # Close Telegram bot
        await self.notifier.close()
        
        logger.info("Shutdown complete")
    
    def _setup_signal_handlers(self) -> None:
        """Setup signal handlers for graceful shutdown."""
        loop = asyncio.get_running_loop()
        
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(
                sig,
                lambda s=sig: asyncio.create_task(self._handle_signal(s))
            )
    
    async def _handle_signal(self, sig: signal.Signals) -> None:
        """Handle shutdown signal."""
        logger.info(f"Received signal {sig.name}, initiating shutdown...")
        self._shutdown_event.set()
    
    @property
    def is_running(self) -> bool:
        """Check if the bot is running."""
        return self._running
    
    @property
    def active_run_count(self) -> int:
        """Get the number of active runs being monitored."""
        return self.run_monitor.active_run_count

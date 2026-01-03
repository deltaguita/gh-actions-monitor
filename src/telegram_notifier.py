"""
Telegram notification module for GitHub Actions Telegram Bot.

Handles sending and editing Telegram messages for workflow status updates.

Uses python-telegram-bot v20+ with asyncio support.
"""
import asyncio
import logging
from typing import Optional
from telegram import Bot
from telegram.constants import ParseMode
from telegram.error import TelegramError, RetryAfter

from .formatter import MessageFormatter, RunInfo
from .backoff import ExponentialBackoff

logger = logging.getLogger(__name__)


class TelegramNotifierError(Exception):
    """Raised when Telegram notification fails."""
    pass


class TelegramNotifier:
    """
    Handles Telegram message operations for workflow notifications.
    
    Implements exponential backoff for transient errors.
    """
    
    def __init__(self, bot_token: str, chat_id: str, test_mode: bool = False):
        """
        Initialize Telegram notifier.
        
        Args:
            bot_token: Telegram bot token from @BotFather
            chat_id: Telegram chat ID for notifications
            test_mode: If True, don't actually send messages
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.test_mode = test_mode
        self.backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        
        if not test_mode:
            self.bot = Bot(token=bot_token)
        else:
            self.bot = None
        
        # Track message IDs for test mode
        self._test_message_counter = 0
    
    async def send_run_started(self, run_info: RunInfo) -> int:
        """
        Send notification for a newly discovered workflow run.
        
        Args:
            run_info: Information about the workflow run
            
        Returns:
            Telegram message ID for later editing
            
        Raises:
            TelegramNotifierError: If sending fails after retries
        """
        message = MessageFormatter.format_run_started(run_info)
        return await self._send_message(message)
    
    async def update_run_status(self, message_id: int, run_info: RunInfo) -> None:
        """
        Edit existing message with updated workflow status.
        
        Args:
            message_id: Telegram message ID to edit
            run_info: Updated workflow run information
            
        Raises:
            TelegramNotifierError: If editing fails after retries
        """
        message = MessageFormatter.format_run_status(run_info)
        await self._edit_message(message_id, message)
    
    async def send_run_completed(self, message_id: int, run_info: RunInfo) -> None:
        """
        Edit message with final workflow status.
        
        Args:
            message_id: Telegram message ID to edit
            run_info: Final workflow run information
            
        Raises:
            TelegramNotifierError: If editing fails after retries
        """
        message = MessageFormatter.format_run_completed(run_info)
        await self._edit_message(message_id, message)
    
    async def _send_message(self, text: str, max_retries: int = 3) -> int:
        """
        Send a message with retry logic.
        
        Args:
            text: HTML-formatted message text
            max_retries: Maximum retry attempts
            
        Returns:
            Message ID
            
        Raises:
            TelegramNotifierError: If sending fails after all retries
        """
        if self.test_mode:
            self._test_message_counter += 1
            logger.info(f"[TEST MODE] Would send message: {text[:100]}...")
            return self._test_message_counter
        
        last_error = None
        
        for attempt in range(max_retries):
            try:
                message = await self.bot.send_message(
                    chat_id=self.chat_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True
                )
                self.backoff.reset()
                logger.info(f"Sent message {message.message_id}")
                return message.message_id
                
            except RetryAfter as e:
                # Telegram rate limit - wait the specified time
                logger.warning(f"Rate limited, waiting {e.retry_after}s")
                await asyncio.sleep(e.retry_after)
                
            except TelegramError as e:
                last_error = TelegramNotifierError(f"Telegram error: {e}")
                logger.warning(f"Telegram error (attempt {attempt + 1}/{max_retries}): {e}")
                
            except Exception as e:
                last_error = TelegramNotifierError(f"Unexpected error: {e}")
                logger.warning(f"Unexpected error (attempt {attempt + 1}/{max_retries}): {e}")
            
            # Wait before retry
            if attempt < max_retries - 1:
                delay = self.backoff.next_delay()
                logger.info(f"Retrying in {delay}s...")
                await asyncio.sleep(delay)
        
        raise last_error or TelegramNotifierError("Failed to send message after all retries")
    
    async def _edit_message(self, message_id: int, text: str, max_retries: int = 3) -> None:
        """
        Edit a message with retry logic.
        
        Args:
            message_id: Message ID to edit
            text: New HTML-formatted message text
            max_retries: Maximum retry attempts
            
        Raises:
            TelegramNotifierError: If editing fails after all retries
        """
        if self.test_mode:
            logger.info(f"[TEST MODE] Would edit message {message_id}: {text[:100]}...")
            return
        
        last_error = None
        
        for attempt in range(max_retries):
            try:
                await self.bot.edit_message_text(
                    chat_id=self.chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True
                )
                self.backoff.reset()
                logger.debug(f"Edited message {message_id}")
                return
                
            except RetryAfter as e:
                logger.warning(f"Rate limited, waiting {e.retry_after}s")
                await asyncio.sleep(e.retry_after)
                
            except TelegramError as e:
                # Check if message wasn't modified (same content)
                if "message is not modified" in str(e).lower():
                    logger.debug(f"Message {message_id} not modified (same content)")
                    return
                
                last_error = TelegramNotifierError(f"Telegram error: {e}")
                logger.warning(f"Telegram error (attempt {attempt + 1}/{max_retries}): {e}")
                
            except Exception as e:
                last_error = TelegramNotifierError(f"Unexpected error: {e}")
                logger.warning(f"Unexpected error (attempt {attempt + 1}/{max_retries}): {e}")
            
            # Wait before retry
            if attempt < max_retries - 1:
                delay = self.backoff.next_delay()
                logger.info(f"Retrying in {delay}s...")
                await asyncio.sleep(delay)
        
        # Log error but don't raise - editing failures shouldn't stop monitoring
        logger.error(f"Failed to edit message {message_id}: {last_error}")
    
    async def close(self) -> None:
        """Close the bot session."""
        if self.bot and hasattr(self.bot, 'close'):
            try:
                await self.bot.close()
            except Exception as e:
                logger.warning(f"Error closing bot: {e}")

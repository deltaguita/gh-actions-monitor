"""
Exponential backoff module for GitHub Actions Telegram Bot.

Implements exponential backoff strategy for handling transient errors
when communicating with GitHub CLI and Telegram API.

Usage:
    backoff = ExponentialBackoff()
    
    while True:
        try:
            result = await some_api_call()
            backoff.reset()  # Reset on success
            break
        except TransientError:
            delay = backoff.next_delay()
            await asyncio.sleep(delay)
"""
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ExponentialBackoff:
    """
    Exponential backoff calculator for retry logic.
    
    Calculates delay times that increase exponentially with each failure,
    up to a maximum delay. Resets to initial delay on success.
    
    Attributes:
        initial: Initial delay in seconds (default: 1.0)
        maximum: Maximum delay in seconds (default: 60.0)
        multiplier: Factor to multiply delay by on each failure (default: 2.0)
    
    Example:
        backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        # Delays: 1, 2, 4, 8, 16, 32, 60, 60, 60, ...
    """
    initial: float = 1.0
    maximum: float = 60.0
    multiplier: float = 2.0
    
    def __post_init__(self):
        """Initialize current delay to initial value."""
        self._current = self.initial
        self._attempt = 0
    
    def next_delay(self) -> float:
        """
        Get the next delay value and update internal state.
        
        Returns:
            The delay in seconds to wait before the next retry.
        """
        delay = self._current
        self._attempt += 1
        self._current = min(self._current * self.multiplier, self.maximum)
        
        logger.debug(f"Backoff attempt {self._attempt}: delay={delay}s, next={self._current}s")
        return delay
    
    def reset(self) -> None:
        """Reset the backoff to initial state after a successful operation."""
        self._current = self.initial
        self._attempt = 0
        logger.debug("Backoff reset to initial state")
    
    @property
    def current_delay(self) -> float:
        """Get the current delay value without advancing."""
        return self._current
    
    @property
    def attempt_count(self) -> int:
        """Get the number of attempts made."""
        return self._attempt
    
    def calculate_delay(self, attempt: int) -> float:
        """
        Calculate the delay for a specific attempt number.
        
        This is a pure function that doesn't modify internal state.
        Useful for testing and prediction.
        
        Args:
            attempt: The attempt number (0-indexed)
            
        Returns:
            The delay in seconds for that attempt.
        """
        if attempt < 0:
            raise ValueError("Attempt number must be non-negative")
        
        delay = self.initial * (self.multiplier ** attempt)
        return min(delay, self.maximum)

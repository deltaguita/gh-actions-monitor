"""
Exponential backoff tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 12: Exponential backoff calculation
"""
import pytest
from hypothesis import given, strategies as st, settings
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.backoff import ExponentialBackoff


class TestExponentialBackoffUnit:
    """Unit tests for ExponentialBackoff."""
    
    def test_initial_delay(self):
        """Test that first delay is the initial value."""
        backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        assert backoff.next_delay() == 1.0
    
    def test_delay_doubles(self):
        """Test that delay doubles with each call."""
        backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        
        assert backoff.next_delay() == 1.0
        assert backoff.next_delay() == 2.0
        assert backoff.next_delay() == 4.0
        assert backoff.next_delay() == 8.0
    
    def test_delay_capped_at_maximum(self):
        """Test that delay is capped at maximum."""
        backoff = ExponentialBackoff(initial=1.0, maximum=10.0, multiplier=2.0)
        
        # 1, 2, 4, 8, 10, 10, ...
        assert backoff.next_delay() == 1.0
        assert backoff.next_delay() == 2.0
        assert backoff.next_delay() == 4.0
        assert backoff.next_delay() == 8.0
        assert backoff.next_delay() == 10.0
        assert backoff.next_delay() == 10.0
    
    def test_reset(self):
        """Test that reset returns to initial state."""
        backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        
        backoff.next_delay()
        backoff.next_delay()
        backoff.next_delay()
        
        backoff.reset()
        
        assert backoff.next_delay() == 1.0
        assert backoff.attempt_count == 1
    
    def test_calculate_delay_pure(self):
        """Test that calculate_delay is a pure function."""
        backoff = ExponentialBackoff(initial=1.0, maximum=60.0, multiplier=2.0)
        
        # Should not affect internal state
        assert backoff.calculate_delay(0) == 1.0
        assert backoff.calculate_delay(1) == 2.0
        assert backoff.calculate_delay(2) == 4.0
        assert backoff.calculate_delay(10) == 60.0  # Capped
        
        # Internal state should still be at initial
        assert backoff.current_delay == 1.0
        assert backoff.attempt_count == 0
    
    def test_calculate_delay_negative_raises(self):
        """Test that negative attempt raises ValueError."""
        backoff = ExponentialBackoff()
        
        with pytest.raises(ValueError):
            backoff.calculate_delay(-1)
    
    def test_custom_parameters(self):
        """Test with custom initial, maximum, and multiplier."""
        backoff = ExponentialBackoff(initial=0.5, maximum=30.0, multiplier=3.0)
        
        # 0.5, 1.5, 4.5, 13.5, 30, 30, ...
        assert backoff.next_delay() == 0.5
        assert backoff.next_delay() == 1.5
        assert backoff.next_delay() == 4.5
        assert backoff.next_delay() == 13.5
        assert backoff.next_delay() == 30.0


class TestExponentialBackoffProperties:
    """Property-based tests for ExponentialBackoff."""
    
    # Feature: gh-actions-telegram-bot, Property 12: Exponential backoff calculation
    @given(
        attempt=st.integers(min_value=0, max_value=20),
        initial=st.floats(min_value=0.1, max_value=10.0, allow_nan=False, allow_infinity=False),
        maximum=st.floats(min_value=10.0, max_value=120.0, allow_nan=False, allow_infinity=False),
        multiplier=st.floats(min_value=1.5, max_value=4.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=100)
    def test_exponential_backoff_calculation(self, attempt, initial, maximum, multiplier):
        """
        Property 12: Exponential backoff calculation
        For any consecutive error count n, backoff time should equal min(initial * multiplier^n, maximum).
        Validates: Requirements 6.1, 6.2
        """
        backoff = ExponentialBackoff(initial=initial, maximum=maximum, multiplier=multiplier)
        
        calculated = backoff.calculate_delay(attempt)
        expected = min(initial * (multiplier ** attempt), maximum)
        
        assert abs(calculated - expected) < 1e-9
    
    @given(
        initial=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
        maximum=st.floats(min_value=10.0, max_value=60.0, allow_nan=False, allow_infinity=False),
        multiplier=st.floats(min_value=1.5, max_value=3.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=100)
    def test_delay_never_exceeds_maximum(self, initial, maximum, multiplier):
        """
        Property: Delay never exceeds maximum
        For any configuration, backoff time should never exceed maximum.
        Validates: Requirements 6.1, 6.2
        """
        backoff = ExponentialBackoff(initial=initial, maximum=maximum, multiplier=multiplier)
        
        # Call next_delay many times
        for _ in range(50):
            delay = backoff.next_delay()
            assert delay <= maximum
    
    @given(
        initial=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
        maximum=st.floats(min_value=10.0, max_value=60.0, allow_nan=False, allow_infinity=False),
        multiplier=st.floats(min_value=1.5, max_value=3.0, allow_nan=False, allow_infinity=False),
        num_calls=st.integers(min_value=1, max_value=10)
    )
    @settings(max_examples=100)
    def test_reset_returns_to_initial(self, initial, maximum, multiplier, num_calls):
        """
        Property: Reset returns to initial state
        For any configuration, after reset() the first next_delay() should return initial.
        Validates: Requirements 6.1, 6.2
        """
        backoff = ExponentialBackoff(initial=initial, maximum=maximum, multiplier=multiplier)
        
        # Make some calls
        for _ in range(num_calls):
            backoff.next_delay()
        
        # Reset
        backoff.reset()
        
        # First delay should be initial
        assert backoff.next_delay() == initial
    
    @given(
        initial=st.floats(min_value=0.1, max_value=5.0, allow_nan=False, allow_infinity=False),
        maximum=st.floats(min_value=10.0, max_value=60.0, allow_nan=False, allow_infinity=False),
        multiplier=st.floats(min_value=1.5, max_value=3.0, allow_nan=False, allow_infinity=False)
    )
    @settings(max_examples=100)
    def test_delays_are_monotonically_increasing(self, initial, maximum, multiplier):
        """
        Property: Delays are monotonically increasing (until capped)
        For any configuration, consecutive backoff times should be monotonically increasing (until reaching maximum).
        Validates: Requirements 6.1, 6.2
        """
        backoff = ExponentialBackoff(initial=initial, maximum=maximum, multiplier=multiplier)
        
        prev_delay = 0
        for _ in range(20):
            delay = backoff.next_delay()
            assert delay >= prev_delay
            prev_delay = delay

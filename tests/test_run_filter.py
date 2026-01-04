"""
Run filtering tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 6: User trigger filtering
"""
import pytest
from hypothesis import given, strategies as st, settings, assume
from pathlib import Path
from typing import List, Dict, Any

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.github_client import GitHubClient


# Strategy for generating valid usernames
valid_username = st.text(
    min_size=1, max_size=39,
    alphabet=st.characters(whitelist_categories=('L', 'N'), whitelist_characters='-')
).filter(lambda x: x and not x.startswith('-') and not x.endswith('-'))


def make_run(triggering_actor: str, run_id: int = 12345) -> Dict[str, Any]:
    """Helper to create a run dictionary."""
    return {
        "databaseId": run_id,
        "displayTitle": "Test Run",
        "headBranch": "main",
        "status": "in_progress",
        "conclusion": None,
        "url": f"https://github.com/owner/repo/actions/runs/{run_id}",
        "workflowName": "CI",
        "triggeringActor": {"login": triggering_actor}
    }


class TestRunFilterUnit:
    """Unit tests for run filtering."""
    
    def test_filter_single_matching_user(self):
        """Test filtering with single matching user."""
        runs = [
            make_run("testuser", 1),
            make_run("otheruser", 2),
            make_run("testuser", 3)
        ]
        
        result = GitHubClient.filter_runs_by_user(runs, "testuser")
        
        assert len(result) == 2
        assert all(r["triggeringActor"]["login"] == "testuser" for r in result)
    
    def test_filter_no_matching_user(self):
        """Test filtering with no matching users."""
        runs = [
            make_run("user1", 1),
            make_run("user2", 2),
            make_run("user3", 3)
        ]
        
        result = GitHubClient.filter_runs_by_user(runs, "testuser")
        
        assert len(result) == 0
    
    def test_filter_all_matching_user(self):
        """Test filtering when all runs match."""
        runs = [
            make_run("testuser", 1),
            make_run("testuser", 2),
            make_run("testuser", 3)
        ]
        
        result = GitHubClient.filter_runs_by_user(runs, "testuser")
        
        assert len(result) == 3
    
    def test_filter_empty_list(self):
        """Test filtering empty list."""
        result = GitHubClient.filter_runs_by_user([], "testuser")
        
        assert len(result) == 0
    
    def test_filter_missing_triggering_actor(self):
        """Test filtering with missing triggeringActor field."""
        runs = [
            {"databaseId": 1, "status": "in_progress"},
            make_run("testuser", 2)
        ]
        
        result = GitHubClient.filter_runs_by_user(runs, "testuser")
        
        assert len(result) == 1
        assert result[0]["databaseId"] == 2
    
    def test_filter_case_sensitive(self):
        """Test that filtering is case-sensitive."""
        runs = [
            make_run("TestUser", 1),
            make_run("testuser", 2),
            make_run("TESTUSER", 3)
        ]
        
        result = GitHubClient.filter_runs_by_user(runs, "testuser")
        
        assert len(result) == 1
        assert result[0]["databaseId"] == 2


class TestRunFilterProperties:
    """Property-based tests for run filtering."""
    
    # Feature: gh-actions-telegram-bot, Property 6: User trigger filtering
    @given(
        target_user=valid_username,
        other_users=st.lists(valid_username, min_size=0, max_size=10),
        num_target_runs=st.integers(min_value=0, max_value=10),
        num_other_runs=st.integers(min_value=0, max_value=10)
    )
    @settings(max_examples=100)
    def test_user_trigger_filtering(self, target_user, other_users, num_target_runs, num_other_runs):
        """
        Property 6: User trigger filtering
        For any workflow run list and target username, filtered results should only contain
        runs where triggeringActor.login matches the target username.
        Validates: Requirements 3.3
        """
        # Filter out target_user from other_users to avoid confusion
        other_users = [u for u in other_users if u != target_user]
        
        # Create runs
        runs = []
        run_id = 1
        
        # Add runs by target user
        for _ in range(num_target_runs):
            runs.append(make_run(target_user, run_id))
            run_id += 1
        
        # Add runs by other users
        for i in range(num_other_runs):
            if other_users:
                user = other_users[i % len(other_users)]
                runs.append(make_run(user, run_id))
                run_id += 1
        
        # Filter
        result = GitHubClient.filter_runs_by_user(runs, target_user)
        
        # All results should be from target user
        for run in result:
            assert run["triggeringActor"]["login"] == target_user
        
        # Result count should equal number of target runs
        assert len(result) == num_target_runs
    
    @given(
        runs=st.lists(
            st.fixed_dictionaries({
                "databaseId": st.integers(min_value=1, max_value=10**9),
                "triggeringActor": st.fixed_dictionaries({
                    "login": valid_username
                })
            }),
            min_size=0, max_size=20
        ),
        target_user=valid_username
    )
    @settings(max_examples=100)
    def test_filter_result_subset(self, runs, target_user):
        """
        Property: Filtered result is always a subset of input
        The filtered result should be a subset of the input list.
        Validates: Requirements 3.3
        """
        result = GitHubClient.filter_runs_by_user(runs, target_user)
        
        # Result length should be <= input length
        assert len(result) <= len(runs)
        
        # All result items should be in original list
        for run in result:
            assert run in runs
    
    @given(
        runs=st.lists(
            st.fixed_dictionaries({
                "databaseId": st.integers(min_value=1, max_value=10**9),
                "triggeringActor": st.fixed_dictionaries({
                    "login": valid_username
                })
            }),
            min_size=0, max_size=20
        ),
        target_user=valid_username
    )
    @settings(max_examples=100)
    def test_filter_idempotent(self, runs, target_user):
        """
        Property: Filtering is idempotent
        Filtering the same list twice should produce the same result.
        Validates: Requirements 3.3
        """
        result1 = GitHubClient.filter_runs_by_user(runs, target_user)
        result2 = GitHubClient.filter_runs_by_user(result1, target_user)
        
        assert result1 == result2

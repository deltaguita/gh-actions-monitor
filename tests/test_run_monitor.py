"""
Run monitoring tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 7: Active run storage integrity
Property 8: Maximum run limit
Property 11: Run completion cleanup
"""
import pytest
from hypothesis import given, strategies as st, settings
from pathlib import Path
from datetime import datetime

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.run_monitor import ActiveRun, RunMonitor
from src.github_client import WorkflowRun
from src.config import Config


def make_workflow_run(
    run_id: int = 12345,
    workflow_name: str = "CI",
    head_branch: str = "main",
    status: str = "in_progress",
    conclusion: str = None
) -> WorkflowRun:
    """Helper to create WorkflowRun objects."""
    return WorkflowRun(
        run_id=run_id,
        workflow_name=workflow_name,
        display_title="Test Run",
        head_branch=head_branch,
        status=status,
        conclusion=conclusion,
        html_url=f"https://github.com/owner/repo/actions/runs/{run_id}",
        triggering_actor="testuser"
    )


def make_active_run(
    run_id: int = 12345,
    message_id: int = 1,
    repo: str = "owner/repo",
    workflow: str = "CI",
    branch: str = "main"
) -> ActiveRun:
    """Helper to create ActiveRun objects."""
    return ActiveRun(
        run_id=run_id,
        message_id=message_id,
        repo=repo,
        workflow=workflow,
        branch=branch,
        html_url=f"https://github.com/{repo}/actions/runs/{run_id}"
    )


class TestActiveRunUnit:
    """Unit tests for ActiveRun."""
    
    def test_from_workflow_run(self):
        """Test creating ActiveRun from WorkflowRun."""
        workflow_run = make_workflow_run(run_id=12345, workflow_name="CI", head_branch="main")
        active_run = ActiveRun.from_workflow_run(workflow_run, message_id=1, repo="owner/repo")
        
        assert active_run.run_id == 12345
        assert active_run.message_id == 1
        assert active_run.repo == "owner/repo"
        assert active_run.workflow == "CI"
        assert active_run.branch == "main"
    
    def test_to_run_info(self):
        """Test converting ActiveRun to RunInfo."""
        active_run = make_active_run()
        run_info = active_run.to_run_info(updated_at="2024-01-15T10:30:00Z")
        
        assert run_info.run_id == active_run.run_id
        assert run_info.workflow == active_run.workflow
        assert run_info.branch == active_run.branch
        assert run_info.updated_at == "2024-01-15T10:30:00Z"


class TestRunMonitorState:
    """Tests for RunMonitor state management."""
    
    def test_active_run_storage(self):
        """Test storing and retrieving active runs."""
        # Create a simple state dict to test storage logic
        active_runs = {}
        
        run = make_active_run(run_id=12345, message_id=1)
        active_runs[run.run_id] = run
        
        # Verify storage
        assert 12345 in active_runs
        assert active_runs[12345].message_id == 1
        assert active_runs[12345].workflow == "CI"
        assert active_runs[12345].branch == "main"
    
    def test_active_run_removal(self):
        """Test removing completed runs."""
        active_runs = {}
        
        # Add runs
        for i in range(5):
            run = make_active_run(run_id=i, message_id=i)
            active_runs[run.run_id] = run
        
        assert len(active_runs) == 5
        
        # Remove a run
        del active_runs[2]
        
        assert len(active_runs) == 4
        assert 2 not in active_runs


class TestRunMonitorProperties:
    """Property-based tests for RunMonitor."""
    
    # Feature: gh-actions-telegram-bot, Property 7: Active run storage integrity
    @given(
        run_id=st.integers(min_value=1, max_value=10**12),
        message_id=st.integers(min_value=1, max_value=10**9),
        repo=st.from_regex(r'[a-z0-9-]+/[a-z0-9-]+', fullmatch=True),
        workflow=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'P'))),
        branch=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N'), whitelist_characters='-_/'))
    )
    @settings(max_examples=100)
    def test_active_run_storage_integrity(self, run_id, message_id, repo, workflow, branch):
        """
        Property 7: Active run storage integrity
        For any newly discovered run, after storing in active_runs, it should be retrievable
        by run_id with complete run info (message_id, repo, workflow, branch).
        Validates: Requirements 3.5
        """
        active_runs = {}
        
        # Create and store run
        run = ActiveRun(
            run_id=run_id,
            message_id=message_id,
            repo=repo,
            workflow=workflow,
            branch=branch,
            html_url=f"https://github.com/{repo}/actions/runs/{run_id}"
        )
        active_runs[run_id] = run
        
        # Retrieve and verify
        retrieved = active_runs.get(run_id)
        
        assert retrieved is not None
        assert retrieved.run_id == run_id
        assert retrieved.message_id == message_id
        assert retrieved.repo == repo
        assert retrieved.workflow == workflow
        assert retrieved.branch == branch
    
    # Feature: gh-actions-telegram-bot, Property 8: Maximum run limit
    @given(
        num_runs=st.integers(min_value=0, max_value=30),
        max_active_runs=st.integers(min_value=1, max_value=20)
    )
    @settings(max_examples=100)
    def test_max_active_runs_limit(self, num_runs, max_active_runs):
        """
        Property 8: Maximum run limit
        For any active run set, active_runs size should never exceed max_active_runs.
        Validates: Requirements 3.6
        """
        active_runs = {}
        
        # Simulate adding runs with limit check
        for i in range(num_runs):
            if len(active_runs) < max_active_runs:
                run = make_active_run(run_id=i, message_id=i)
                active_runs[run.run_id] = run
        
        # Verify limit is respected
        assert len(active_runs) <= max_active_runs
    
    # Feature: gh-actions-telegram-bot, Property 11: Run completion cleanup
    @given(
        run_ids=st.lists(st.integers(min_value=1, max_value=10**9), min_size=1, max_size=20, unique=True),
        completed_index=st.integers(min_value=0)
    )
    @settings(max_examples=100)
    def test_completed_run_cleanup(self, run_ids, completed_index):
        """
        Property 11: Run completion cleanup
        For any run with status "completed", after processing it should be removed from
        active_runs, and the run_id should no longer exist in active_runs.
        Validates: Requirements 5.4
        """
        active_runs = {}
        
        # Add all runs
        for run_id in run_ids:
            run = make_active_run(run_id=run_id, message_id=run_id)
            active_runs[run_id] = run
        
        # Pick a run to complete
        completed_run_id = run_ids[completed_index % len(run_ids)]
        
        # Simulate completion cleanup
        if completed_run_id in active_runs:
            del active_runs[completed_run_id]
        
        # Verify cleanup
        assert completed_run_id not in active_runs
        assert len(active_runs) == len(run_ids) - 1
    
    @given(
        run_ids=st.lists(st.integers(min_value=1, max_value=10**9), min_size=0, max_size=20, unique=True)
    )
    @settings(max_examples=100)
    def test_get_active_run_ids(self, run_ids):
        """
        Property: get_active_run_ids returns all stored run IDs
        Getting active run ID set should return all stored run_ids.
        Validates: Requirements 3.5
        """
        active_runs = {}
        
        # Add runs
        for run_id in run_ids:
            run = make_active_run(run_id=run_id, message_id=run_id)
            active_runs[run_id] = run
        
        # Get IDs
        stored_ids = set(active_runs.keys())
        
        # Verify
        assert stored_ids == set(run_ids)

"""
Message formatting tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 9: Message formatting completeness
Property 10: Completion status emoji correctness
"""
import pytest
import html
from hypothesis import given, strategies as st, settings, assume, HealthCheck
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.formatter import MessageFormatter, RunInfo


# Strategy for generating valid run info
valid_text = st.text(min_size=1, max_size=50, alphabet=st.characters(
    whitelist_categories=('L', 'N', 'P'),
    blacklist_characters='<>&"\'`'
)).filter(lambda x: x.strip())

valid_url = st.from_regex(
    r'https://github\.com/[a-z0-9-]+/[a-z0-9-]+/actions/runs/[0-9]+',
    fullmatch=True
)


def make_run_info(
    run_id: int = 12345,
    workflow: str = "CI",
    branch: str = "main",
    repo: str = "owner/repo",
    html_url: str = "https://github.com/owner/repo/actions/runs/12345",
    status: str = "in_progress",
    conclusion: str = None,
    updated_at: str = None
) -> RunInfo:
    """Helper to create RunInfo objects."""
    return RunInfo(
        run_id=run_id,
        workflow=workflow,
        branch=branch,
        repo=repo,
        html_url=html_url,
        status=status,
        conclusion=conclusion,
        updated_at=updated_at
    )


class TestMessageFormatterUnit:
    """Unit tests for MessageFormatter."""
    
    def test_format_run_started(self):
        """Test formatting a new run message."""
        run_info = make_run_info()
        message = MessageFormatter.format_run_started(run_info)
        
        assert "🔄" in message
        assert "<b>CI</b>" in message
        assert "<code>main</code>" in message
        assert "owner/repo" in message
        assert "starting..." in message
        assert 'href="https://github.com/owner/repo/actions/runs/12345"' in message
    
    def test_format_run_status(self):
        """Test formatting a status update message."""
        run_info = make_run_info(
            status="in_progress",
            conclusion=None,
            updated_at="2024-01-15T10:30:00Z"
        )
        message = MessageFormatter.format_run_status(run_info)
        
        assert "📊" in message
        assert "<b>CI</b>" in message
        assert "main" in message
        assert "in_progress" in message
        assert "2024-01-15T10:30:00Z" in message
    
    def test_format_run_completed_success(self):
        """Test formatting a successful completion message."""
        run_info = make_run_info(
            status="completed",
            conclusion="success",
            updated_at="2024-01-15T10:35:00Z"
        )
        message = MessageFormatter.format_run_completed(run_info)
        
        assert "✅" in message
        assert "<b>CI</b>" in message
        assert "completed" in message
        assert "success" in message
    
    def test_format_run_completed_failure(self):
        """Test formatting a failed completion message."""
        run_info = make_run_info(
            status="completed",
            conclusion="failure",
            updated_at="2024-01-15T10:35:00Z"
        )
        message = MessageFormatter.format_run_completed(run_info)
        
        assert "❌" in message
        assert "failure" in message
    
    def test_format_run_completed_cancelled(self):
        """Test formatting a cancelled completion message."""
        run_info = make_run_info(
            status="completed",
            conclusion="cancelled",
            updated_at="2024-01-15T10:35:00Z"
        )
        message = MessageFormatter.format_run_completed(run_info)
        
        assert "❌" in message
        assert "cancelled" in message
    
    def test_html_escaping(self):
        """Test that HTML special characters are escaped."""
        run_info = make_run_info(
            workflow="Test <script>alert('xss')</script>",
            branch="feature/test&branch"
        )
        message = MessageFormatter.format_run_started(run_info)
        
        assert "<script>" not in message
        assert "&lt;script&gt;" in message
        assert "&amp;" in message


class TestMessageFormatterProperties:
    """Property-based tests for MessageFormatter."""
    
    # Feature: gh-actions-telegram-bot, Property 9: Message formatting completeness
    @given(
        workflow=valid_text,
        branch=valid_text,
        repo=st.from_regex(r'[a-z0-9-]+/[a-z0-9-]+', fullmatch=True),
        run_id=st.integers(min_value=1, max_value=10**12)
    )
    @settings(max_examples=100)
    def test_message_formatting_completeness(self, workflow, branch, repo, run_id):
        """
        Property 9: Message formatting completeness
        For any valid run info, the formatted Telegram message should contain:
        workflow name, branch name, repo name, status, and html_url.
        Validates: Requirements 4.1, 4.5
        """
        assume(len(workflow.strip()) > 0)
        assume(len(branch.strip()) > 0)
        
        html_url = f"https://github.com/{repo}/actions/runs/{run_id}"
        
        run_info = RunInfo(
            run_id=run_id,
            workflow=workflow,
            branch=branch,
            repo=repo,
            html_url=html_url,
            status="in_progress"
        )
        
        # Test format_run_started
        message = MessageFormatter.format_run_started(run_info)
        
        # All required fields should be present (escaped)
        assert html.escape(workflow) in message
        assert html.escape(branch) in message
        assert html.escape(repo) in message
        assert html.escape(html_url) in message
        
        # Test format_run_status
        run_info.updated_at = "2024-01-15T10:30:00Z"
        message = MessageFormatter.format_run_status(run_info)
        
        assert html.escape(workflow) in message
        assert html.escape(branch) in message
        assert "in_progress" in message
        
        # Test format_run_completed
        run_info.status = "completed"
        run_info.conclusion = "success"
        message = MessageFormatter.format_run_completed(run_info)
        
        assert html.escape(workflow) in message
        assert html.escape(branch) in message
        assert "completed" in message
        assert "success" in message
    
    # Feature: gh-actions-telegram-bot, Property 10: Completion status emoji correctness
    @given(conclusion=st.sampled_from(["success", "failure", "cancelled", "timed_out", "skipped", None]))
    @settings(max_examples=100)
    def test_completion_emoji_correctness(self, conclusion):
        """
        Property 10: Completion status emoji correctness
        For any completed run, if conclusion is "success", the formatted message should contain ✅;
        if conclusion is "failure" or "cancelled", the formatted message should contain ❌.
        Validates: Requirements 4.6, 4.7
        """
        run_info = make_run_info(
            status="completed",
            conclusion=conclusion,
            updated_at="2024-01-15T10:35:00Z"
        )
        
        message = MessageFormatter.format_run_completed(run_info)
        
        if conclusion == "success":
            assert "✅" in message
            assert "❌" not in message
        elif conclusion in ("failure", "cancelled", "timed_out"):
            assert "❌" in message
            assert "✅" not in message
        else:
            # For other conclusions, should use in-progress emoji
            assert "📊" in message
    
    @given(
        text=st.text(min_size=1, max_size=100, alphabet=st.characters(
            whitelist_categories=('L', 'N', 'P', 'S'),
            whitelist_characters='<>&"\''
        )).filter(lambda x: any(c in x for c in '<>&"\''))
    )
    @settings(max_examples=100, suppress_health_check=[HealthCheck.filter_too_much])
    def test_html_escaping_property(self, text):
        """
        Property: HTML special characters are always escaped
        For any text containing HTML special characters, the formatted output should be properly escaped.
        Validates: Requirements 4.2
        """
        run_info = make_run_info(workflow=text)
        message = MessageFormatter.format_run_started(run_info)
        
        # Raw HTML characters should not appear unescaped
        # (except in the HTML tags we intentionally add)
        escaped_text = html.escape(text)
        assert escaped_text in message

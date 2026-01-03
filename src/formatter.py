"""
Message formatting module for GitHub Actions Telegram Bot.

Formats workflow status messages for Telegram using HTML parsing mode.

Message Formats:
- New run: 🔄 <b>{workflow}</b> on <code>{branch}</code> ({repo})
           Status: starting... <a href="{url}">View</a>
           
- Status update: 📊 <b>{workflow}</b>/{branch}
                 Status: {status} ({conclusion})
                 Jobs:
                   ✅ prepare
                   ⏳ test
                 Updated: {updated_at}
                 
- Completed (success): ✅ <b>{workflow}</b>/{branch}
                       Status: completed (success)
                       Jobs:
                         ✅ prepare
                         ✅ test
                       Updated: {updated_at}
                       
- Completed (failure): ❌ <b>{workflow}</b>/{branch}
                       Status: completed (failure)
                       Jobs:
                         ✅ prepare
                         ❌ test
                       Updated: {updated_at}
"""
import html
import logging
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class JobInfo:
    """Information about a job within a workflow run."""
    name: str
    status: str
    conclusion: Optional[str] = None


@dataclass
class RunInfo:
    """Information about a GitHub Actions workflow run."""
    run_id: int
    workflow: str
    branch: str
    repo: str
    html_url: str
    status: str = "in_progress"
    conclusion: Optional[str] = None
    updated_at: Optional[str] = None
    jobs: List[JobInfo] = field(default_factory=list)


class MessageFormatter:
    """
    Formats Telegram messages for GitHub Actions workflow status.
    
    All messages use HTML parsing mode and properly escape user-provided content.
    """
    
    # Emoji constants
    EMOJI_STARTING = "🔄"
    EMOJI_IN_PROGRESS = "📊"
    EMOJI_SUCCESS = "✅"
    EMOJI_FAILURE = "❌"
    EMOJI_QUEUED = "⏳"
    EMOJI_SKIPPED = "⏭️"
    
    @classmethod
    def format_run_started(cls, run_info: RunInfo) -> str:
        """
        Format a message for a newly discovered workflow run.
        
        Args:
            run_info: Information about the workflow run
            
        Returns:
            HTML-formatted message string
        """
        workflow = cls._escape(run_info.workflow)
        branch = cls._escape(run_info.branch)
        repo = cls._escape(run_info.repo)
        url = cls._escape(run_info.html_url)
        
        return (
            f"{cls.EMOJI_STARTING} <b>{workflow}</b> on <code>{branch}</code> ({repo})\n"
            f"Status: starting... <a href=\"{url}\">View</a>"
        )
    
    @classmethod
    def format_run_status(cls, run_info: RunInfo) -> str:
        """
        Format a status update message for an in-progress workflow run.
        
        Args:
            run_info: Information about the workflow run
            
        Returns:
            HTML-formatted message string
        """
        workflow = cls._escape(run_info.workflow)
        branch = cls._escape(run_info.branch)
        repo = cls._escape(run_info.repo)
        status = cls._escape(run_info.status)
        conclusion = cls._escape(run_info.conclusion or "None")
        updated_at = cls._escape(run_info.updated_at or "Unknown")
        url = cls._escape(run_info.html_url)
        
        lines = [
            f"{cls.EMOJI_IN_PROGRESS} <b>{workflow}</b> on <code>{branch}</code> ({repo})",
            f"Status: {status} ({conclusion})",
        ]
        
        # Add jobs section if available
        if run_info.jobs:
            lines.append("Jobs:")
            for job in run_info.jobs:
                emoji = cls._get_job_emoji(job.status, job.conclusion)
                job_name = cls._escape(job.name)
                lines.append(f"  {emoji} {job_name}")
        
        lines.append(f"Updated: {updated_at}")
        lines.append(f"<a href=\"{url}\">View</a>")
        
        return "\n".join(lines)
    
    @classmethod
    def format_run_completed(cls, run_info: RunInfo) -> str:
        """
        Format a final status message for a completed workflow run.
        
        Args:
            run_info: Information about the workflow run
            
        Returns:
            HTML-formatted message string with appropriate emoji
        """
        workflow = cls._escape(run_info.workflow)
        branch = cls._escape(run_info.branch)
        repo = cls._escape(run_info.repo)
        status = cls._escape(run_info.status)
        conclusion = cls._escape(run_info.conclusion or "unknown")
        updated_at = cls._escape(run_info.updated_at or "Unknown")
        url = cls._escape(run_info.html_url)
        
        # Choose emoji based on conclusion
        emoji = cls._get_completion_emoji(run_info.conclusion)
        
        lines = [
            f"{emoji} <b>{workflow}</b> on <code>{branch}</code> ({repo})",
            f"Status: {status} ({conclusion})",
        ]
        
        # Add jobs section if available
        if run_info.jobs:
            lines.append("Jobs:")
            for job in run_info.jobs:
                job_emoji = cls._get_job_emoji(job.status, job.conclusion)
                job_name = cls._escape(job.name)
                lines.append(f"  {job_emoji} {job_name}")
        
        lines.append(f"Updated: {updated_at}")
        lines.append(f"<a href=\"{url}\">View</a>")
        
        return "\n".join(lines)
    
    @classmethod
    def _get_job_emoji(cls, status: str, conclusion: Optional[str]) -> str:
        """
        Get the appropriate emoji for a job status.
        
        Args:
            status: The job status (queued, in_progress, completed)
            conclusion: The job conclusion (success, failure, skipped, etc.)
            
        Returns:
            Emoji string
        """
        if status == "completed":
            if conclusion == "success":
                return cls.EMOJI_SUCCESS
            elif conclusion == "skipped":
                return cls.EMOJI_SKIPPED
            else:
                return cls.EMOJI_FAILURE
        elif status == "in_progress":
            return cls.EMOJI_QUEUED
        else:  # queued, waiting, pending
            return cls.EMOJI_QUEUED
    
    @classmethod
    def _get_completion_emoji(cls, conclusion: Optional[str]) -> str:
        """
        Get the appropriate emoji for a workflow conclusion.
        
        Args:
            conclusion: The workflow conclusion (success, failure, cancelled, etc.)
            
        Returns:
            Emoji string
        """
        if conclusion == "success":
            return cls.EMOJI_SUCCESS
        elif conclusion in ("failure", "cancelled", "timed_out"):
            return cls.EMOJI_FAILURE
        else:
            return cls.EMOJI_IN_PROGRESS
    
    @staticmethod
    def _escape(text: Optional[str]) -> str:
        """
        Escape HTML special characters in text.
        
        Args:
            text: Text to escape
            
        Returns:
            HTML-escaped text
        """
        if text is None:
            return ""
        return html.escape(str(text))
    
    @classmethod
    def contains_required_fields(cls, message: str, run_info: RunInfo) -> bool:
        """
        Check if a formatted message contains all required fields.
        
        Args:
            message: The formatted message
            run_info: The run info used to format the message
            
        Returns:
            True if all required fields are present
        """
        required = [
            cls._escape(run_info.workflow),
            cls._escape(run_info.branch),
        ]
        
        return all(field in message for field in required)

"""
Pytest configuration and fixtures for GitHub Actions Telegram Bot tests.
"""
import pytest
import os
from typing import Dict, List, Any


@pytest.fixture
def sample_env_vars() -> Dict[str, str]:
    """Sample environment variables for testing."""
    return {
        "BOT_TOKEN": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz",
        "CHAT_ID": "123456789",
        "GITHUB_TOKEN": "ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "GITHUB_USERNAME": "testuser",
        "REPOS": "owner1/repo1,owner2/repo2,owner3/repo3"
    }


@pytest.fixture
def sample_run_list_response() -> List[Dict[str, Any]]:
    """Sample gh run list response."""
    return [
        {
            "databaseId": 12345678,
            "displayTitle": "CI Pipeline",
            "headBranch": "main",
            "status": "in_progress",
            "conclusion": None,
            "url": "https://github.com/owner/repo/actions/runs/12345678",
            "workflowName": "CI",
            "triggeringActor": {"login": "testuser"}
        },
        {
            "databaseId": 12345679,
            "displayTitle": "Deploy",
            "headBranch": "feature-branch",
            "status": "in_progress",
            "conclusion": None,
            "url": "https://github.com/owner/repo/actions/runs/12345679",
            "workflowName": "Deploy",
            "triggeringActor": {"login": "otheruser"}
        }
    ]


@pytest.fixture
def sample_run_view_response() -> Dict[str, Any]:
    """Sample gh run view response."""
    return {
        "status": "completed",
        "conclusion": "success",
        "updatedAt": "2024-01-15T10:30:00Z",
        "url": "https://github.com/owner/repo/actions/runs/12345678"
    }


@pytest.fixture
def valid_repos() -> List[str]:
    """List of valid repository formats."""
    return [
        "owner/repo",
        "my-org/my-repo",
        "user123/project-name",
        "org/repo-with-dashes"
    ]


@pytest.fixture
def invalid_repos() -> List[str]:
    """List of invalid repository formats."""
    return [
        "invalid",
        "no-slash",
        "/missing-owner",
        "missing-repo/",
        "",
        "too/many/slashes"
    ]

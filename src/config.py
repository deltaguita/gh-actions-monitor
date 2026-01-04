"""
Configuration loading module for GitHub Actions Telegram Bot.

Environment Variables (can also be set in .env file):
- BOT_TOKEN: Telegram bot token from @BotFather
- CHAT_ID: Telegram chat ID for notifications
- GITHUB_TOKEN: GitHub Personal Access Token with actions:read scope
- GITHUB_USERNAME: GitHub username to filter workflows by triggering actor
- REPOS: Comma-separated list of repositories (owner/repo format, 3-10 repos)

Example .env file:
    BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrsTUVwxyz
    CHAT_ID=123456789
    GITHUB_TOKEN=ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    GITHUB_USERNAME=myusername
    REPOS=owner/repo1,owner/repo2,owner/repo3
"""
import os
import re
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Dict
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Config:
    """Configuration for the GitHub Actions Telegram Bot."""
    bot_token: str
    chat_id: str
    github_token: str
    github_username: str
    repos: List[str]
    log_file: str = "/var/log/gh-bot.log"
    discovery_interval: int = 30  # seconds (discover new runs)
    monitor_interval: int = 10    # seconds (update status)
    max_active_runs: int = 20
    min_repos: int = 1
    max_repos: int = 10


class ConfigError(Exception):
    """Raised when configuration is invalid or missing."""
    pass


class ConfigLoader:
    """Loads and validates configuration from environment variables and .env file."""
    
    # Required environment variables (GITHUB_TOKEN is optional if gh CLI is authenticated)
    REQUIRED_VARS = ["BOT_TOKEN", "CHAT_ID", "GITHUB_USERNAME", "REPOS"]
    
    # Regex pattern for valid repository format: owner/repo
    REPO_PATTERN = re.compile(r'^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$')
    
    @classmethod
    def load(cls, env: Optional[Dict[str, str]] = None, env_file: Optional[Path] = None) -> Config:
        """
        Load configuration from environment variables and optional .env file.
        
        Args:
            env: Optional dictionary of environment variables (for testing)
            env_file: Optional path to .env file
            
        Returns:
            Config object with validated configuration
            
        Raises:
            ConfigError: If required variables are missing or invalid
        """
        # Load .env file if it exists
        if env_file is None:
            env_file = Path.cwd() / ".env"
        
        if env is None:
            env = dict(os.environ)
        
        # Always try to load from .env file if it exists
        if env_file.exists():
            cls._load_env_file(env_file, env)
        
        # Check for missing required variables
        missing = [var for var in cls.REQUIRED_VARS if not env.get(var)]
        if missing:
            raise ConfigError(f"Missing required environment variables: {', '.join(missing)}")
        
        # Parse and validate repositories
        repos = cls.validate_repos(env["REPOS"])
        
        # Validate repository count
        if len(repos) < 1:
            raise ConfigError(f"At least 1 repository required, got {len(repos)}")
        if len(repos) > 10:
            raise ConfigError(f"Maximum 10 repositories allowed, got {len(repos)}")
        
        return Config(
            bot_token=env["BOT_TOKEN"],
            chat_id=env["CHAT_ID"],
            github_token=env.get("GITHUB_TOKEN", ""),  # Optional, gh CLI can use its own auth
            github_username=env["GITHUB_USERNAME"],
            repos=repos
        )
    
    @classmethod
    def _load_env_file(cls, env_file: Path, env: Dict[str, str]) -> None:
        """
        Load environment variables from .env file.
        
        Args:
            env_file: Path to .env file
            env: Dictionary to update with loaded variables
        """
        try:
            with open(env_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    # Skip empty lines and comments
                    if not line or line.startswith('#'):
                        continue
                    # Parse KEY=VALUE format
                    if '=' in line:
                        key, value = line.split('=', 1)
                        key = key.strip()
                        value = value.strip()
                        # Remove quotes if present
                        if value and value[0] in ('"', "'") and value[-1] == value[0]:
                            value = value[1:-1]
                        # Only set if not already in environment
                        if key not in env or not env[key]:
                            env[key] = value
            logger.info(f"Loaded environment variables from {env_file}")
        except Exception as e:
            logger.warning(f"Failed to load .env file: {e}")
    
    @classmethod
    def validate_repos(cls, repos_str: str) -> List[str]:
        """
        Parse and validate repository list from comma-separated string.
        
        Args:
            repos_str: Comma-separated list of repositories (owner/repo format)
            
        Returns:
            List of valid repository strings
            
        Raises:
            ConfigError: If no valid repositories found
        """
        if not repos_str:
            raise ConfigError("REPOS cannot be empty")
        
        valid_repos = []
        invalid_repos = []
        
        for repo in repos_str.split(','):
            repo = repo.strip()
            if not repo:
                continue
            
            if cls.REPO_PATTERN.match(repo):
                valid_repos.append(repo)
            else:
                invalid_repos.append(repo)
                logger.warning(f"Invalid repository format, skipping: {repo}")
        
        if invalid_repos:
            logger.warning(f"Skipped {len(invalid_repos)} invalid repositories: {invalid_repos}")
        
        if not valid_repos:
            raise ConfigError("No valid repositories found in REPOS")
        
        return valid_repos

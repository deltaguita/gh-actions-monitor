"""
Configuration loading tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 1: Config loading consistency
Property 2: Missing config error handling
Property 3: Repository count limits
"""
import pytest
import tempfile
from pathlib import Path
from hypothesis import given, strategies as st, settings, assume, HealthCheck

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import Config, ConfigLoader, ConfigError


def get_sample_env_vars():
    """Helper function to get fresh sample env vars."""
    return {
        "BOT_TOKEN": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz",
        "CHAT_ID": "123456789",
        "GITHUB_TOKEN": "ghp_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx",
        "GITHUB_USERNAME": "testuser",
        "REPOS": "owner1/repo1,owner2/repo2,owner3/repo3"
    }


class TestConfigLoaderUnit:
    """Unit tests for ConfigLoader."""
    
    def test_load_valid_config(self, sample_env_vars):
        """Test loading valid configuration."""
        config = ConfigLoader.load(env=sample_env_vars)
        
        assert config.bot_token == sample_env_vars["BOT_TOKEN"]
        assert config.chat_id == sample_env_vars["CHAT_ID"]
        assert config.github_token == sample_env_vars["GITHUB_TOKEN"]
        assert config.github_username == sample_env_vars["GITHUB_USERNAME"]
        assert len(config.repos) == 3
    
    def test_missing_bot_token_raises_error(self, sample_env_vars):
        """Test that missing BOT_TOKEN raises ConfigError."""
        del sample_env_vars["BOT_TOKEN"]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "BOT_TOKEN" in str(exc_info.value)
    
    def test_missing_chat_id_raises_error(self, sample_env_vars):
        """Test that missing CHAT_ID raises ConfigError."""
        del sample_env_vars["CHAT_ID"]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "CHAT_ID" in str(exc_info.value)
    
    def test_missing_github_token_raises_error(self, sample_env_vars):
        """Test that missing GITHUB_TOKEN raises ConfigError."""
        del sample_env_vars["GITHUB_TOKEN"]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "GITHUB_TOKEN" in str(exc_info.value)
    
    def test_missing_github_username_raises_error(self, sample_env_vars):
        """Test that missing GITHUB_USERNAME raises ConfigError."""
        del sample_env_vars["GITHUB_USERNAME"]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "GITHUB_USERNAME" in str(exc_info.value)
    
    def test_missing_repos_raises_error(self, sample_env_vars):
        """Test that missing REPOS raises ConfigError."""
        del sample_env_vars["REPOS"]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "REPOS" in str(exc_info.value)
    
    def test_load_from_env_file(self, sample_env_vars):
        """Test loading configuration from .env file."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
            for key, value in sample_env_vars.items():
                f.write(f"{key}={value}\n")
            env_file_path = Path(f.name)
        
        try:
            config = ConfigLoader.load(env={}, env_file=env_file_path)
            
            assert config.bot_token == sample_env_vars["BOT_TOKEN"]
            assert config.chat_id == sample_env_vars["CHAT_ID"]
        finally:
            env_file_path.unlink(missing_ok=True)
    
    def test_too_few_repos_raises_error(self, sample_env_vars):
        """Test that empty repos raises ConfigError."""
        sample_env_vars["REPOS"] = ""
        
        with pytest.raises(ConfigError):
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
    
    def test_too_many_repos_raises_error(self, sample_env_vars):
        """Test that more than 10 repos raises ConfigError."""
        repos = ",".join([f"owner/repo{i}" for i in range(11)])
        sample_env_vars["REPOS"] = repos
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=sample_env_vars, env_file=Path("/nonexistent/.env"))
        
        assert "10" in str(exc_info.value)


class TestConfigLoaderProperties:
    """Property-based tests for ConfigLoader."""
    
    # Strategy for generating valid config values
    valid_token = st.text(min_size=10, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N')))
    valid_chat_id = st.integers(min_value=1, max_value=10**12).map(str)
    valid_username = st.text(min_size=1, max_size=39, alphabet=st.characters(whitelist_categories=('L', 'N'), whitelist_characters='-'))
    
    # Feature: gh-actions-telegram-bot, Property 1: Config loading consistency
    @given(
        bot_token=valid_token,
        chat_id=valid_chat_id,
        github_token=valid_token,
        github_username=valid_username
    )
    @settings(max_examples=100)
    def test_config_loading_consistency(self, bot_token, chat_id, github_token, github_username):
        """
        Property 1: Config loading consistency
        For any valid environment variable configuration, ConfigLoader should correctly
        load all config values, and loaded values should exactly match the original values.
        Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5
        """
        assume(len(bot_token.strip()) > 0)
        assume(len(github_token.strip()) > 0)
        assume(len(github_username.strip()) > 0)
        # Filter out usernames that start with hyphen (invalid GitHub username)
        assume(not github_username.startswith('-'))
        
        repos = "owner1/repo1,owner2/repo2,owner3/repo3"
        
        env = {
            "BOT_TOKEN": bot_token,
            "CHAT_ID": chat_id,
            "GITHUB_TOKEN": github_token,
            "GITHUB_USERNAME": github_username,
            "REPOS": repos
        }
        
        config = ConfigLoader.load(env=env)
        
        assert config.bot_token == bot_token
        assert config.chat_id == chat_id
        assert config.github_token == github_token
        assert config.github_username == github_username
    
    # Feature: gh-actions-telegram-bot, Property 2: Missing config error handling
    @given(missing_var=st.sampled_from(ConfigLoader.REQUIRED_VARS))
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_missing_config_error_handling(self, missing_var):
        """
        Property 2: Missing config error handling
        For any configuration missing required environment variables, ConfigLoader.load()
        should raise ConfigError, and the error message should contain the missing variable name.
        Validates: Requirements 1.7
        """
        env_vars = get_sample_env_vars()
        del env_vars[missing_var]
        
        with pytest.raises(ConfigError) as exc_info:
            ConfigLoader.load(env=env_vars, env_file=Path("/nonexistent/.env"))
        
        assert missing_var in str(exc_info.value)
    
    # Feature: gh-actions-telegram-bot, Property 3: Repository count limits
    @given(num_repos=st.integers(min_value=0, max_value=15))
    @settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
    def test_repo_count_limits(self, num_repos):
        """
        Property 3: Repository count limits
        For any REPOS configuration, if the repository count is less than 1 or more than 10,
        ConfigLoader should raise ConfigError.
        Validates: Requirements 1.8
        """
        env_vars = get_sample_env_vars()
        repos = ",".join([f"owner/repo{i}" for i in range(num_repos)])
        env_vars["REPOS"] = repos
        
        if num_repos < 1 or num_repos > 10:
            with pytest.raises(ConfigError):
                ConfigLoader.load(env=env_vars, env_file=Path("/nonexistent/.env"))
        else:
            config = ConfigLoader.load(env=env_vars, env_file=Path("/nonexistent/.env"))
            assert len(config.repos) == num_repos

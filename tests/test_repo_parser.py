"""
Repository parsing tests for GitHub Actions Telegram Bot.

Feature: gh-actions-telegram-bot
Property 4: Repository parsing roundtrip
Property 5: Invalid repository filtering
"""
import pytest
from hypothesis import given, strategies as st, settings, assume
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import ConfigLoader, ConfigError


# Strategy for generating valid repository names
valid_repo_name = st.from_regex(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,38}', fullmatch=True)
valid_repo = st.tuples(valid_repo_name, valid_repo_name).map(lambda t: f"{t[0]}/{t[1]}")


class TestRepoParserUnit:
    """Unit tests for repository parsing."""
    
    def test_parse_valid_repos(self):
        """Test parsing valid repository list."""
        repos_str = "owner1/repo1,owner2/repo2,owner3/repo3"
        result = ConfigLoader.validate_repos(repos_str)
        
        assert result == ["owner1/repo1", "owner2/repo2", "owner3/repo3"]
    
    def test_parse_repos_with_whitespace(self):
        """Test parsing repos with extra whitespace."""
        repos_str = "  owner1/repo1 , owner2/repo2 ,  owner3/repo3  "
        result = ConfigLoader.validate_repos(repos_str)
        
        assert result == ["owner1/repo1", "owner2/repo2", "owner3/repo3"]
    
    def test_skip_invalid_repos(self):
        """Test that invalid repos are skipped."""
        repos_str = "valid/repo,invalid,another/valid,also-invalid"
        result = ConfigLoader.validate_repos(repos_str)
        
        assert result == ["valid/repo", "another/valid"]
    
    def test_empty_repos_raises_error(self):
        """Test that empty REPOS raises ConfigError."""
        with pytest.raises(ConfigError):
            ConfigLoader.validate_repos("")
    
    def test_all_invalid_repos_raises_error(self):
        """Test that all invalid repos raises ConfigError."""
        with pytest.raises(ConfigError):
            ConfigLoader.validate_repos("invalid,also-invalid,no-slash")
    
    def test_repos_with_dashes_and_underscores(self):
        """Test repos with dashes and underscores."""
        repos_str = "my-org/my-repo,user_name/repo_name,org/repo-with-dashes"
        result = ConfigLoader.validate_repos(repos_str)
        
        assert len(result) == 3
    
    def test_repos_with_dots(self):
        """Test repos with dots in name."""
        repos_str = "owner/repo.js,org/my.project,user/test.repo"
        result = ConfigLoader.validate_repos(repos_str)
        
        assert len(result) == 3


class TestRepoParserProperties:
    """Property-based tests for repository parsing."""
    
    # Feature: gh-actions-telegram-bot, Property 4: Repository parsing roundtrip
    @given(repos=st.lists(valid_repo, min_size=1, max_size=10, unique=True))
    @settings(max_examples=100)
    def test_repo_parsing_roundtrip(self, repos):
        """
        Property 4: Repository parsing roundtrip
        For any valid "owner/repo" format repository list, converting to comma-separated
        string and parsing back should produce the same result as the original list.
        Validates: Requirements 2.1
        """
        # Filter out any repos that might not match the pattern
        valid_repos = [r for r in repos if ConfigLoader.REPO_PATTERN.match(r)]
        assume(len(valid_repos) >= 1)
        
        repos_str = ",".join(valid_repos)
        parsed = ConfigLoader.validate_repos(repos_str)
        
        assert parsed == valid_repos
    
    # Feature: gh-actions-telegram-bot, Property 5: Invalid repository filtering
    @given(
        valid=st.lists(valid_repo, min_size=1, max_size=5, unique=True),
        invalid=st.lists(
            st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))).filter(
                lambda x: '/' not in x
            ),
            min_size=0, max_size=5
        )
    )
    @settings(max_examples=100)
    def test_invalid_repo_filtering(self, valid, invalid):
        """
        Property 5: Invalid repository filtering
        For any mixed list containing valid and invalid format repositories, validate_repos
        should only return valid format repositories, and result length should be <= input length.
        Validates: Requirements 2.2, 2.3
        """
        # Filter valid repos to ensure they match the pattern
        valid_repos = [r for r in valid if ConfigLoader.REPO_PATTERN.match(r)]
        assume(len(valid_repos) >= 1)
        
        # Mix valid and invalid repos
        all_repos = valid_repos + invalid
        repos_str = ",".join(all_repos)
        
        result = ConfigLoader.validate_repos(repos_str)
        
        # All results should be valid format
        for repo in result:
            assert ConfigLoader.REPO_PATTERN.match(repo)
        
        # Result length should be <= input length
        assert len(result) <= len(all_repos)
        
        # All valid repos should be in result
        for repo in valid_repos:
            assert repo in result
        
        # No invalid repos should be in result
        for repo in invalid:
            if not ConfigLoader.REPO_PATTERN.match(repo):
                assert repo not in result

#!/usr/bin/env python3
"""
GitHub Actions Telegram Bot - Main Entry Point

A Raspberry Pi-optimized Python Telegram bot that monitors GitHub Actions
workflows triggered by a specific user.

Features:
- Pure outbound connections (no exposed ports)
- Memory-only state (no database)
- Real-time status updates via Telegram message editing
- Exponential backoff for error handling
- Graceful shutdown support

Environment Variables (can also be set in .env file):
- BOT_TOKEN: Telegram bot token from @BotFather
- CHAT_ID: Telegram chat ID for notifications
- GITHUB_TOKEN: GitHub Personal Access Token with actions:read scope
- GITHUB_USERNAME: GitHub username to filter workflows by triggering actor
- REPOS: Comma-separated list of repositories (owner/repo format, 3-10 repos)

Usage:
    python main.py           # Normal mode
    python main.py --test    # Test mode with mock responses

Requirements:
- Python 3.9+
- gh CLI installed and authenticated
- python-telegram-bot>=20.0
- python-dotenv>=1.0.0
"""
import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.config import ConfigLoader, ConfigError
from src.bot import GHActionsBot


def setup_logging(log_file: str = None, debug: bool = False) -> None:
    """
    Setup logging configuration.
    
    Args:
        log_file: Path to log file (optional)
        debug: Enable debug logging
    """
    level = logging.DEBUG if debug else logging.INFO
    
    # Format
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.addHandler(console_handler)
    
    # File handler (if specified)
    if log_file:
        try:
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except Exception as e:
            logging.warning(f"Could not setup file logging to {log_file}: {e}")
    
    # Reduce noise from libraries
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    logging.getLogger('telegram').setLevel(logging.WARNING)


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='GitHub Actions Telegram Bot - Monitor your CI/CD pipelines',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py                    # Run in normal mode
    python main.py --test             # Run in test mode with mock responses
    python main.py --debug            # Run with debug logging
    python main.py --log /var/log/gh-bot.log  # Log to file

Environment Variables:
    BOT_TOKEN       Telegram bot token from @BotFather
    CHAT_ID         Telegram chat ID for notifications
    GITHUB_TOKEN    GitHub PAT with actions:read scope
    GITHUB_USERNAME Your GitHub username
    REPOS           Comma-separated repos (owner/repo1,owner/repo2)
        """
    )
    
    parser.add_argument(
        '--test',
        action='store_true',
        help='Run in test mode with mock GitHub responses'
    )
    
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    
    parser.add_argument(
        '--log',
        type=str,
        default=None,
        help='Path to log file (default: console only)'
    )
    
    parser.add_argument(
        '--env-file',
        type=str,
        default='.env',
        help='Path to .env file (default: .env)'
    )
    
    return parser.parse_args()


async def main() -> int:
    """
    Main entry point.
    
    Returns:
        Exit code (0 for success, 1 for error)
    """
    args = parse_args()
    
    # Setup logging
    setup_logging(log_file=args.log, debug=args.debug)
    logger = logging.getLogger(__name__)
    
    try:
        # Load configuration
        logger.info("Loading configuration...")
        env_file = Path(args.env_file) if args.env_file else None
        config = ConfigLoader.load(env_file=env_file)
        
        logger.info(f"Configured to monitor {len(config.repos)} repositories:")
        for repo in config.repos:
            logger.info(f"  - {repo}")
        
        # Create and run bot
        bot = GHActionsBot(config=config, test_mode=args.test)
        await bot.run()
        
        return 0
        
    except ConfigError as e:
        logger.error(f"Configuration error: {e}")
        return 1
        
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        return 0
        
    except Exception as e:
        logger.exception(f"Unexpected error: {e}")
        return 1


if __name__ == '__main__':
    exit_code = asyncio.run(main())
    sys.exit(exit_code)

# GitHub Actions Telegram Bot
"""
A Raspberry Pi-optimized Python Telegram bot that monitors GitHub Actions workflows.

Features:
- Pure outbound connections (no exposed ports)
- Memory-only state (no database)
- Real-time status updates via Telegram message editing
- Exponential backoff for error handling
- Graceful shutdown support
"""

__version__ = "1.0.0"

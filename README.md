# GitHub Actions Telegram Bot

A lightweight Python bot that monitors GitHub Actions workflows and sends real-time notifications to Telegram. Optimized for Raspberry Pi deployment.

## Features

- 🔔 Real-time notifications when workflows start and complete
- 📊 Job-level status tracking with emoji indicators
- ✏️ Message editing for status updates (no spam)
- 🔄 Exponential backoff for error handling
- 🔒 Pure outbound connections (no exposed ports)
- 💾 Memory-only state (no database required)
- 🐳 Lightweight and Raspberry Pi friendly

## Message Format

```
🔄 Track Products on main (owner/repo)
Status: starting... View

📊 Track Products on main (owner/repo)
Status: in_progress (None)
Jobs:
  ✅ prepare
  ✅ test
  ⏳ update-exchange-rate
  ⏳ track (0, Job A)
Updated: 2026-01-03T15:10:00Z
View

✅ Track Products on main (owner/repo)
Status: completed (success)
Jobs:
  ✅ prepare
  ✅ test
  ✅ update-exchange-rate
  ✅ track (0, Job A)
Updated: 2026-01-03T15:15:00Z
View
```

## Prerequisites

- Python 3.9+
- [GitHub CLI (gh)](https://cli.github.com/) installed and authenticated
- Telegram Bot Token (from [@BotFather](https://t.me/BotFather))
- GitHub Personal Access Token with `actions:read` scope

## Installation

1. Clone the repository:
```bash
git clone https://github.com/yourusername/gh-actions-monitor.git
cd gh-actions-monitor
```

2. Run the setup script:
```bash
chmod +x setup.sh
./setup.sh
```

Or install manually:
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

3. Create `.env` file:
```bash
cp config.yaml.example .env
```

4. Edit `.env` with your configuration:
```env
BOT_TOKEN=your_telegram_bot_token
CHAT_ID=your_telegram_chat_id
GITHUB_TOKEN=your_github_pat
GITHUB_USERNAME=your_github_username
REPOS=owner/repo1,owner/repo2
```

## Configuration

| Variable | Description |
|----------|-------------|
| `BOT_TOKEN` | Telegram bot token from @BotFather |
| `CHAT_ID` | Telegram chat ID for notifications |
| `GITHUB_TOKEN` | GitHub PAT with `actions:read` scope |
| `GITHUB_USERNAME` | Your GitHub username (filters workflows) |
| `REPOS` | Comma-separated list of repos (1-10) |

### Getting Your Chat ID

1. Start a chat with your bot
2. Send any message
3. Visit: `https://api.telegram.org/bot<BOT_TOKEN>/getUpdates`
4. Find `"chat":{"id":123456789}` in the response

## Usage

### Normal Mode
```bash
python main.py
```

### Test Mode (Mock Responses)
```bash
python main.py --test
```

### Debug Mode
```bash
python main.py --debug
```

### With Log File
```bash
python main.py --log /var/log/gh-bot.log
```

## Running as a Service (systemd)

1. Edit `gh-bot.service` with your paths
2. Install the service:
```bash
sudo cp gh-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable gh-bot
sudo systemctl start gh-bot
```

3. Check status:
```bash
sudo systemctl status gh-bot
sudo journalctl -u gh-bot -f
```

## Project Structure

```
gh-actions-monitor/
├── main.py              # Entry point
├── src/
│   ├── bot.py           # Main bot coordinator
│   ├── config.py        # Configuration loader
│   ├── github_client.py # GitHub API client (via gh CLI)
│   ├── telegram_notifier.py # Telegram message handler
│   ├── run_monitor.py   # Workflow run tracker
│   ├── discovery_loop.py # Repository polling loop
│   ├── formatter.py     # Message formatting
│   └── backoff.py       # Exponential backoff
├── tests/               # Test suite
├── .env                 # Configuration (create from example)
├── requirements.txt     # Python dependencies
├── setup.sh            # Installation script
└── gh-bot.service      # systemd service file
```

## Job Status Emojis

| Emoji | Status |
|-------|--------|
| ✅ | Success |
| ❌ | Failure / Cancelled |
| ⏳ | In Progress / Queued |
| ⏭️ | Skipped |

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage
python -m pytest tests/ --cov=src
```

## License

MIT

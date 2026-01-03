#!/bin/bash
#
# GitHub Actions Telegram Bot - Setup Script
# 
# This script sets up the environment for running the bot on Raspberry Pi.
# Run with: sudo bash setup.sh
#
# Requirements:
# - Raspberry Pi OS (Debian-based)
# - Internet connection
# - GitHub Personal Access Token with actions:read scope
#

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

echo_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root for system-wide installation
if [ "$EUID" -ne 0 ]; then
    echo_warn "Not running as root. Some operations may require sudo."
fi

# Get script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo_info "Setting up GitHub Actions Telegram Bot..."
echo ""

# Step 1: Install gh CLI
echo_info "Step 1: Installing GitHub CLI (gh)..."
if command -v gh &> /dev/null; then
    echo_info "gh CLI already installed: $(gh --version | head -n1)"
else
    echo_info "Installing gh CLI..."
    
    # Detect OS
    if [ -f /etc/debian_version ]; then
        # Debian/Ubuntu/Raspberry Pi OS
        curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo dd of=/usr/share/keyrings/githubcli-archive-keyring.gpg
        sudo chmod go+r /usr/share/keyrings/githubcli-archive-keyring.gpg
        echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
        sudo apt update
        sudo apt install gh -y
    elif [ -f /etc/redhat-release ]; then
        # RHEL/CentOS/Fedora
        sudo dnf install 'dnf-command(config-manager)' -y
        sudo dnf config-manager --add-repo https://cli.github.com/packages/rpm/gh-cli.repo
        sudo dnf install gh -y
    elif command -v brew &> /dev/null; then
        # macOS with Homebrew
        brew install gh
    else
        echo_error "Unsupported OS. Please install gh CLI manually: https://cli.github.com/"
        exit 1
    fi
    
    echo_info "gh CLI installed successfully: $(gh --version | head -n1)"
fi
echo ""

# Step 2: Install Python dependencies
echo_info "Step 2: Installing Python dependencies..."
if command -v pip3 &> /dev/null; then
    pip3 install -r requirements.txt
elif command -v pip &> /dev/null; then
    pip install -r requirements.txt
else
    echo_error "pip not found. Please install Python 3 and pip."
    exit 1
fi
echo_info "Python dependencies installed."
echo ""

# Step 3: Create log directory
echo_info "Step 3: Creating log directory..."
LOG_DIR="/var/log/gh-bot"
if [ -d "$LOG_DIR" ]; then
    echo_info "Log directory already exists: $LOG_DIR"
else
    sudo mkdir -p "$LOG_DIR"
    sudo chown $USER:$USER "$LOG_DIR"
    echo_info "Created log directory: $LOG_DIR"
fi
echo ""

# Step 4: Setup .env file
echo_info "Step 4: Checking .env configuration..."
if [ -f .env ]; then
    echo_info ".env file exists."
else
    if [ -f config.yaml.example ]; then
        echo_warn ".env file not found. Creating from template..."
        cat > .env << 'EOF'
# GitHub Actions Telegram Bot Configuration
# Copy this file to .env and fill in your values

# Telegram Bot Configuration
BOT_TOKEN=your_telegram_bot_token_from_botfather
CHAT_ID=your_telegram_chat_id

# GitHub Configuration
GITHUB_TOKEN=your_github_pat_with_actions_read_scope
GITHUB_USERNAME=your_github_username

# Repositories to monitor (comma-separated, owner/repo format)
REPOS=owner/repo1,owner/repo2,owner/repo3
EOF
        echo_warn "Please edit .env file with your configuration."
    fi
fi
echo ""

# Step 5: Test GitHub authentication
echo_info "Step 5: Testing GitHub CLI authentication..."
if [ -f .env ]; then
    # Load GITHUB_TOKEN from .env
    export $(grep -v '^#' .env | grep GITHUB_TOKEN | xargs)
fi

if [ -n "$GITHUB_TOKEN" ]; then
    echo_info "Authenticating with GitHub..."
    echo "$GITHUB_TOKEN" | gh auth login --with-token 2>/dev/null || true
    
    if gh auth status &> /dev/null; then
        echo_info "GitHub authentication successful!"
        gh auth status
    else
        echo_warn "GitHub authentication may need manual setup."
        echo_warn "Run: echo \$GITHUB_TOKEN | gh auth login --with-token"
    fi
else
    echo_warn "GITHUB_TOKEN not set. Please configure .env file first."
    echo_warn "Then run: echo \$GITHUB_TOKEN | gh auth login --with-token"
fi
echo ""

# Step 6: Test bot (optional)
echo_info "Step 6: Testing bot configuration..."
if [ -f .env ]; then
    echo_info "Running bot in test mode for 5 seconds..."
    timeout 5 python3 main.py --test 2>&1 || true
    echo_info "Test completed."
else
    echo_warn "Skipping test - .env file not configured."
fi
echo ""

# Summary
echo "============================================"
echo_info "Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Edit .env file with your configuration"
echo "  2. Test the bot: python3 main.py --test"
echo "  3. Run normally: python3 main.py"
echo "  4. (Optional) Install systemd service:"
echo "     sudo cp gh-bot.service /etc/systemd/system/"
echo "     sudo systemctl daemon-reload"
echo "     sudo systemctl enable gh-bot"
echo "     sudo systemctl start gh-bot"
echo ""
echo "Logs will be written to: $LOG_DIR/gh-bot.log"
echo "============================================"

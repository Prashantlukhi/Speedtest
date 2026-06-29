#!/bin/bash
# ─────────────────────────────────────────────
#  Internet Speed Monitor — Mac Setup Script
# ─────────────────────────────────────────────

set -e
DIR="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo "🌐  Internet Speed Monitor — Setup"
echo "────────────────────────────────────"

# Check Python
if ! command -v python3 &>/dev/null; then
  echo "❌  Python 3 not found. Install from https://python.org"
  exit 1
fi

PYTHON=$(command -v python3)
echo "✅  Python: $($PYTHON --version)"

# Install dependencies
echo ""
echo "📦  Installing Python dependencies…"
$PYTHON -m pip install --upgrade pip -q
$PYTHON -m pip install -r "$DIR/requirements.txt" -q
echo "✅  Dependencies installed"

# Optional: Create macOS LaunchAgent for auto-start on login
echo ""
read -p "⚙️   Auto-start monitor on Mac login? (y/n): " AUTO
if [[ "$AUTO" =~ ^[Yy]$ ]]; then
  PLIST="$HOME/Library/LaunchAgents/com.speedmonitor.plist"
  cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.speedmonitor</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PYTHON</string>
    <string>$DIR/monitor.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>$DIR</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>$DIR/monitor.log</string>
  <key>StandardErrorPath</key>
  <string>$DIR/monitor_error.log</string>
</dict>
</plist>
PLIST_EOF
  launchctl load "$PLIST" 2>/dev/null || true
  echo "✅  Auto-start configured → $PLIST"
fi

echo ""
echo "────────────────────────────────────"
echo "✅  Setup complete!"
echo ""
echo "▶️   To start the monitor:"
echo "      python3 $DIR/monitor.py"
echo ""
echo "🌍  Open dashboard:"
echo "      http://localhost:5000"
echo ""
echo "⏹️   To stop: press Ctrl+C in the terminal"
echo ""

read -p "▶️   Start the monitor now? (y/n): " START
if [[ "$START" =~ ^[Yy]$ ]]; then
  cd "$DIR"
  $PYTHON monitor.py
fi

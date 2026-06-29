# 🌐 Internet Speed Monitor

A local, private internet speed monitoring tool that runs on your Mac (or Windows PC),
tracks speed history every minute, and shows everything in a beautiful browser dashboard.

---

## 📁 File Structure

```
speed-monitor/
├── monitor.py              ← Main service (run this)
├── requirements.txt        ← Python dependencies
├── setup_mac.sh            ← Mac one-click setup
├── setup_windows.bat       ← Windows one-click setup
├── make_icons.py           ← (already run) generates extension icons
├── config.json             ← Auto-created on first run
├── speed_monitor.db        ← Auto-created SQLite database
├── templates/
│   └── dashboard.html      ← Browser dashboard
└── chrome-extension/       ← Load this folder into Chrome
    ├── manifest.json
    ├── popup.html
    ├── background.js
    └── icons/
```

---

## 🚀 Setup (Mac)

1. Open Terminal
2. Navigate to this folder:
   ```bash
   cd /path/to/speed-monitor
   ```
3. Make the setup script executable and run it:
   ```bash
   chmod +x setup_mac.sh
   ./setup_mac.sh
   ```
4. That's it! Dashboard opens at **http://localhost:5000**

### Or manually:
```bash
pip3 install -r requirements.txt
python3 monitor.py
```

---

## 🚀 Setup (Windows)

1. Double-click `setup_windows.bat`
2. Answer the prompts
3. Dashboard opens at **http://localhost:5000**

### Or manually (Command Prompt):
```bat
pip install -r requirements.txt
python monitor.py
```

---

## 🔧 Chrome Extension Setup

1. Open Chrome → go to `chrome://extensions`
2. Enable **Developer Mode** (top-right toggle)
3. Click **"Load unpacked"**
4. Select the `chrome-extension/` folder
5. The Speed Monitor icon appears in your toolbar ✅

**What the extension shows:**
- 🟢 Green badge = good speed (shows Mbps)
- 🟡 Yellow badge = low speed (below your threshold)
- 🔴 Red badge = no internet
- Click the icon for a quick popup with live stats

---

## 📊 Dashboard Features

| Feature | Detail |
|---|---|
| Download / Upload speed | Full test every 5 min |
| Ping / Latency | Every 1 minute |
| Outage detection | Every 1 minute |
| WiFi name (SSID) | Detected automatically |
| WiFi session history | Which network, when, for how long |
| Connection timeline | Visual bar showing good/low/outage |
| Network devices | Devices on your local network (via ARP scan) |
| Monthly report | 30-day daily average chart |
| Settings panel | Change threshold, monitoring hours, etc. |

---

## ⚙️ Settings (in dashboard or config.json)

| Setting | Default | Description |
|---|---|---|
| `low_speed_threshold_mbps` | 10 | Flag as "low speed" if below this |
| `monitor_start_hour` | 0 | Start monitoring at this hour (0 = midnight) |
| `monitor_end_hour` | 23 | Stop monitoring at this hour |
| `speed_test_interval_minutes` | 5 | Full speed test frequency |
| `history_days` | 30 | How many days of data to keep |
| `port` | 5000 | Dashboard port |

You can edit `config.json` directly or use the Settings panel in the dashboard.

---

## ❓ FAQ

**Does this slow down my internet?**
Minimal impact. The ping check (every 1 min) uses < 1 KB.
The full speed test (every 5 min) uses ~2–5 MB — runs in the background.

**Can I see devices connected to my WiFi?**
Yes! The dashboard shows all devices the ARP table knows about.
This includes IP address, MAC address, and hostname (if available).
Note: Devices that haven't communicated on the network recently may not appear.

**Can I export the data?**
The database is a standard SQLite file (`speed_monitor.db`).
Open it with any SQLite viewer (e.g., DB Browser for SQLite) or export to CSV.

**How do I stop it?**
Press `Ctrl+C` in the terminal window where `monitor.py` is running.

**How do I auto-start it?**
Run the setup script and say "y" to the auto-start question.
On Mac, it uses a LaunchAgent. On Windows, Task Scheduler.

---

## 📋 Evidence for ISP Complaints

The 30-day monthly report and download timeline give you:
- Exact timestamps of outages
- Duration of low-speed periods
- Average daily speed
- WiFi connection history (useful if the issue is router-related)

Screenshot the dashboard before your technician visit!




























Yes, absolutely — and it's actually the **recommended** way to run it. Here's how:

## Mac (Terminal)

```bash
cd /path/to/speed-monitor

# Create the venv
python3 -m venv venv

# Activate it
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the monitor
python monitor.py
```

To stop: `Ctrl+C`
To deactivate the venv later: `deactivate`

---

## Windows (Command Prompt)

```bat
cd \path\to\speed-monitor

python -m venv venv

venv\Scripts\activate

pip install -r requirements.txt

python monitor.py
```

---

## Every time you restart

You only need to **activate** the venv again — no reinstalling:

```bash
cd /path/to/speed-monitor
source venv/bin/activate   # Mac
python monitor.py
```

---

## Auto-start with venv (Mac LaunchAgent)

If you want it to auto-start on login using the venv Python, the `setup_mac.sh` script should point to the venv's Python. Just run this once after creating the venv:

```bash
# In the speed-monitor folder, after creating venv:
PYTHON="$(pwd)/venv/bin/python"
sed -i '' "s|python3|$PYTHON|g" setup_mac.sh
./setup_mac.sh
```

That tells the LaunchAgent to use your venv's Python instead of the system one — so it always finds the installed packages correctly.














The data is stored in a **SQLite database file** that gets auto-created in the same folder as `monitor.py` when you first run it.

So in your case it will be at:

```
/Internet speed/speed_monitor.db
```

---

**What's inside the database — 3 tables:**

| Table | What it stores |
|---|---|
| `speed_tests` | Every ping check + full speed test result (download, upload, ping, WiFi name, timestamp) |
| `wifi_sessions` | Every WiFi connection — which network, when connected, when disconnected |
| `network_devices` | Snapshots of devices seen on your local network |

---

**To view the data visually (free app):**

Download **DB Browser for SQLite** → [sqlitebrowser.org](https://sqlitebrowser.org)

Open the `.db` file and you can browse all tables, filter by date, and export to CSV.

---

**To export to CSV from Terminal** (for sharing with your ISP):

```bash
cd "/Internet speed"

# Export full speed test history
sqlite3 -header -csv speed_monitor.db \
  "SELECT timestamp, download_mbps, upload_mbps, ping_ms, wifi_ssid, has_internet FROM speed_tests WHERE test_type='full' ORDER BY timestamp;" \
  > speed_history.csv

# Export outages only
sqlite3 -header -csv speed_monitor.db \
  "SELECT timestamp, ping_ms, wifi_ssid FROM speed_tests WHERE has_internet=0 ORDER BY timestamp;" \
  > outages.csv
```

This gives you a clean CSV you can email to your ISP as proof.
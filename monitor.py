#!/usr/bin/env python3
"""
Internet Speed Monitor v1.0
Cross-platform (Mac / Windows / Linux) — local speed monitoring service
Dashboard: http://localhost:5000
"""

import os
import sqlite3
import subprocess
import platform
import json
import socket
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

try:
    import speedtest as speedtest_lib
except ImportError:
    print("❌  Missing dependency. Run:  pip install -r requirements.txt")
    raise

try:
    from flask import Flask, jsonify, request
    from flask_cors import CORS
except ImportError:
    print("❌  Missing dependency. Run:  pip install -r requirements.txt")
    raise

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ImportError:
    print("❌  Missing dependency. Run:  pip install -r requirements.txt")
    raise

# ──────────────────────────────────────────────
# PATHS & DEFAULTS
# ──────────────────────────────────────────────

BASE_DIR    = Path(__file__).parent
CONFIG_FILE = BASE_DIR / "config.json"
DB_FILE     = BASE_DIR / "speed_monitor.db"
SYSTEM      = platform.system()   # Darwin | Windows | Linux

DEFAULT_CONFIG = {
    "low_speed_threshold_mbps": 10.0,
    "monitor_start_hour": 0,
    "monitor_end_hour": 23,
    "ping_interval_minutes": 1,
    "speed_test_interval_minutes": 5,
    "history_days": 30,
    "port": 5000
}

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────

def load_config():
    # Start from file or defaults
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE) as f:
            cfg = json.load(f)
        for k, v in DEFAULT_CONFIG.items():
            cfg.setdefault(k, v)
    else:
        cfg = DEFAULT_CONFIG.copy()

    # Environment variables override everything.
    # Set these before running monitor.py:
    #   export SM_LOW_SPEED=5
    #   export SM_START_HOUR=8
    #   export SM_END_HOUR=22
    #   export SM_PING_INTERVAL=1
    #   export SM_INTERVAL=5
    #   export SM_HISTORY_DAYS=30
    #   export SM_PORT=5000
    env_map = {
        "SM_LOW_SPEED":     ("low_speed_threshold_mbps",    float),
        "SM_START_HOUR":    ("monitor_start_hour",           int),
        "SM_END_HOUR":      ("monitor_end_hour",             int),
        "SM_PING_INTERVAL": ("ping_interval_minutes",        int),
        "SM_INTERVAL":      ("speed_test_interval_minutes",  int),
        "SM_HISTORY_DAYS":  ("history_days",                 int),
        "SM_PORT":          ("port",                         int),
    }
    for env_key, (cfg_key, cast) in env_map.items():
        val = os.environ.get(env_key)
        if val is not None:
            try:
                cfg[cfg_key] = cast(val)
                print(f"[config] {cfg_key} = {cfg[cfg_key]}  (from ${env_key})")
            except ValueError:
                print(f"[config] WARNING: invalid value for ${env_key}: {val!r}")

    return cfg

def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)

config = load_config()

# ──────────────────────────────────────────────
# DATABASE
# ──────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS speed_tests (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp     TEXT    NOT NULL,
            download_mbps REAL,
            upload_mbps   REAL,
            ping_ms       REAL,
            wifi_ssid     TEXT,
            is_low_speed  INTEGER DEFAULT 0,
            has_internet  INTEGER DEFAULT 1,
            test_type     TEXT    DEFAULT 'full'
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS wifi_sessions (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            ssid             TEXT,
            connected_at     TEXT NOT NULL,
            disconnected_at  TEXT
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS network_devices (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_time   TEXT NOT NULL,
            ip_address  TEXT,
            mac_address TEXT,
            hostname    TEXT
        )
    """)

    # Indexes for fast queries
    c.execute("CREATE INDEX IF NOT EXISTS idx_ts      ON speed_tests(timestamp)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_session ON wifi_sessions(connected_at)")

    conn.commit()
    conn.close()

def cleanup_old_data():
    cutoff = (datetime.now() - timedelta(days=config["history_days"])).isoformat()
    conn = get_db()
    conn.execute("DELETE FROM speed_tests      WHERE timestamp    < ?", (cutoff,))
    conn.execute("DELETE FROM wifi_sessions    WHERE connected_at < ?", (cutoff,))
    conn.execute("DELETE FROM network_devices  WHERE scan_time    < ?", (cutoff,))
    conn.commit()
    conn.close()
    print(f"[cleanup] Removed records older than {config['history_days']} days")

# ──────────────────────────────────────────────
# WIFI / NETWORK HELPERS
# ──────────────────────────────────────────────

def get_wifi_ssid() -> str:
    try:
        if SYSTEM == "Darwin":
            # Try airport utility first
            airport = (
                "/System/Library/PrivateFrameworks/Apple80211.framework"
                "/Versions/Current/Resources/airport"
            )
            r = subprocess.run([airport, "-I"], capture_output=True, text=True, timeout=5)
            for line in r.stdout.splitlines():
                if " SSID:" in line and "BSSID" not in line:
                    return line.split("SSID:")[1].strip()
            # Fallback: networksetup
            r2 = subprocess.run(
                ["networksetup", "-getairportnetwork", "en0"],
                capture_output=True, text=True, timeout=5
            )
            if "Current Wi-Fi Network:" in r2.stdout:
                return r2.stdout.split("Current Wi-Fi Network:")[1].strip()

        elif SYSTEM == "Windows":
            r = subprocess.run(
                ["netsh", "wlan", "show", "interfaces"],
                capture_output=True, text=True, timeout=5
            )
            for line in r.stdout.splitlines():
                if "SSID" in line and "BSSID" not in line:
                    parts = line.split(":", 1)
                    if len(parts) == 2:
                        return parts[1].strip()

        elif SYSTEM == "Linux":
            r = subprocess.run(["iwgetid", "-r"], capture_output=True, text=True, timeout=5)
            ssid = r.stdout.strip()
            if ssid:
                return ssid

    except Exception as e:
        print(f"[wifi] SSID error: {e}")

    return "Unknown"


def check_internet() -> bool:
    try:
        socket.setdefaulttimeout(3)
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("8.8.8.8", 53))
        s.close()
        return True
    except Exception:
        return False


def get_ping_ms():
    """Measure latency via TCP connection to 8.8.8.8:53 — fast and reliable."""
    import time
    samples = []
    for _ in range(3):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2)
            t0 = time.monotonic()
            s.connect(("8.8.8.8", 53))
            samples.append((time.monotonic() - t0) * 1000)
            s.close()
        except Exception:
            pass
    return round(sum(samples) / len(samples), 1) if samples else None


def scan_network_devices():
    devices = []
    try:
        r = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=10)
        for line in r.stdout.splitlines():
            ip_m  = re.search(r"\((\d+\.\d+\.\d+\.\d+)\)", line)
            mac_m = re.search(r"([0-9a-fA-F]{1,2}[:\-]){5}[0-9a-fA-F]{1,2}", line)
            host_m = re.match(r"^(\S+)\s+\(", line)
            if ip_m and mac_m:
                ip = ip_m.group(1)
                if ip.endswith(".255") or ip == "127.0.0.1":
                    continue
                devices.append({
                    "ip":       ip,
                    "mac":      mac_m.group(0),
                    "hostname": host_m.group(1) if host_m else ""
                })
    except Exception as e:
        print(f"[devices] Scan error: {e}")
    return devices

# ──────────────────────────────────────────────
# WIFI SESSION TRACKING
# ──────────────────────────────────────────────

_current_ssid:       str  = None
_current_session_id: int  = None
_db_lock = threading.Lock()

def update_wifi_session(ssid: str):
    global _current_ssid, _current_session_id

    if ssid == _current_ssid:
        return

    now = datetime.now().isoformat()
    with _db_lock:
        conn = get_db()
        if _current_session_id:
            conn.execute(
                "UPDATE wifi_sessions SET disconnected_at = ? WHERE id = ?",
                (now, _current_session_id)
            )
        if ssid and ssid != "Unknown":
            cur = conn.execute(
                "INSERT INTO wifi_sessions (ssid, connected_at) VALUES (?, ?)",
                (ssid, now)
            )
            _current_session_id = cur.lastrowid
        else:
            _current_session_id = None
        _current_ssid = ssid
        conn.commit()
        conn.close()
    print(f"[wifi] Network changed → {ssid}")

# ──────────────────────────────────────────────
# MONITORING TASKS
# ──────────────────────────────────────────────

def is_monitoring_active() -> bool:
    hour  = datetime.now().hour
    start = config["monitor_start_hour"]
    end   = config["monitor_end_hour"]
    if start <= end:
        return start <= hour <= end
    return hour >= start or hour <= end   # overnight window


def run_ping_check():
    """Every 1 minute: lightweight connectivity + latency check."""
    if not is_monitoring_active():
        return

    now         = datetime.now().isoformat()
    ssid        = get_wifi_ssid()
    update_wifi_session(ssid)
    has_internet = check_internet()
    ping        = get_ping_ms()   # always attempt; returns None if unreachable

    with _db_lock:
        conn = get_db()
        conn.execute(
            """INSERT INTO speed_tests
               (timestamp, ping_ms, wifi_ssid, has_internet, test_type)
               VALUES (?, ?, ?, ?, 'ping')""",
            (now, ping, ssid, 1 if has_internet else 0)
        )
        conn.commit()
        conn.close()

    status = f"ping={ping}ms" if ping else "NO INTERNET"
    print(f"[{now[:19]}] 🏓 {status}  WiFi={ssid}")


def run_speed_test():
    """Every N minutes: full download + upload speed test."""
    if not is_monitoring_active():
        return
    if not check_internet():
        print("[speed] No internet — skipping speed test")
        return

    now  = datetime.now().isoformat()
    ssid = get_wifi_ssid()

    print(f"[{now[:19]}] ⚡ Running speed test…")
    try:
        st = speedtest_lib.Speedtest(secure=True)
        st.get_best_server()
        download = st.download() / 1_000_000
        upload   = st.upload()   / 1_000_000
        ping     = st.results.ping
        is_low   = 1 if download < config["low_speed_threshold_mbps"] else 0

        with _db_lock:
            conn = get_db()
            conn.execute(
                """INSERT INTO speed_tests
                   (timestamp, download_mbps, upload_mbps, ping_ms,
                    wifi_ssid, is_low_speed, has_internet, test_type)
                   VALUES (?, ?, ?, ?, ?, ?, 1, 'full')""",
                (now, round(download,2), round(upload,2), round(ping,2), ssid, is_low)
            )
            conn.commit()
            conn.close()

        flag = " ⚠️ LOW" if is_low else ""
        print(f"[{now[:19]}] ↓{download:.1f}  ↑{upload:.1f}  ping={ping:.0f}ms  WiFi={ssid}{flag}")

    except Exception as e:
        print(f"[speed] Error: {e}")


def run_device_scan():
    """Every 15 minutes: snapshot of devices on the local network."""
    if not is_monitoring_active():
        return

    devices = scan_network_devices()
    if not devices:
        return

    now = datetime.now().isoformat()
    with _db_lock:
        conn = get_db()
        for d in devices:
            conn.execute(
                """INSERT INTO network_devices
                   (scan_time, ip_address, mac_address, hostname)
                   VALUES (?, ?, ?, ?)""",
                (now, d["ip"], d["mac"], d["hostname"])
            )
        conn.commit()
        conn.close()
    print(f"[devices] {len(devices)} devices found on network")

# ──────────────────────────────────────────────
# FLASK API
# ──────────────────────────────────────────────

app = Flask(__name__,
            template_folder=str(BASE_DIR / "templates"),
            static_folder=str(BASE_DIR / "static"))
CORS(app)


@app.route("/")
def dashboard():
    html_file = BASE_DIR / "templates" / "dashboard.html"
    return html_file.read_text(encoding="utf-8"), 200, {"Content-Type": "text/html; charset=utf-8"}


@app.route("/api/stats")
def api_stats():
    hours  = request.args.get("hours", 24, type=int)
    cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()

    conn       = get_db()
    tests      = conn.execute(
        "SELECT * FROM speed_tests WHERE timestamp > ? ORDER BY timestamp",
        (cutoff,)
    ).fetchall()
    sessions   = conn.execute(
        "SELECT * FROM wifi_sessions WHERE connected_at > ? ORDER BY connected_at",
        (cutoff,)
    ).fetchall()
    conn.close()

    full  = [t for t in tests if t["test_type"] == "full" and t["download_mbps"]]

    summary = {
        "avg_download":    round(sum(t["download_mbps"] for t in full) / len(full), 2) if full else 0,
        "avg_upload":      round(sum(t["upload_mbps"]   for t in full) / len(full), 2) if full else 0,
        "min_download":    round(min(t["download_mbps"] for t in full), 2) if full else 0,
        "max_download":    round(max(t["download_mbps"] for t in full), 2) if full else 0,
        "outage_count":    sum(1 for t in tests if not t["has_internet"]),
        "low_speed_count": sum(1 for t in full  if t["is_low_speed"]),
        "total_tests":     len(full),
    }

    return jsonify({
        "tests":    [dict(t) for t in tests],
        "sessions": [dict(s) for s in sessions],
        "summary":  summary,
        "config":   config,
    })


@app.route("/api/current")
def api_current():
    conn   = get_db()
    latest = conn.execute(
        "SELECT * FROM speed_tests ORDER BY timestamp DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return jsonify({
        "latest":            dict(latest) if latest else None,
        "ssid":              _current_ssid,
        "monitoring_active": is_monitoring_active(),
        "server_time":       datetime.now().isoformat(),
    })


@app.route("/api/monthly")
def api_monthly():
    cutoff = (datetime.now() - timedelta(days=30)).isoformat()
    conn   = get_db()
    rows   = conn.execute("""
        SELECT
            DATE(timestamp)                                                       AS day,
            AVG(CASE WHEN test_type='full' THEN download_mbps END)                AS avg_download,
            AVG(CASE WHEN test_type='full' THEN upload_mbps   END)                AS avg_upload,
            AVG(ping_ms)                                                          AS avg_ping,
            SUM(CASE WHEN has_internet = 0          THEN 1 ELSE 0 END)            AS outage_count,
            SUM(CASE WHEN is_low_speed = 1          THEN 1 ELSE 0 END)            AS low_speed_count,
            COUNT(CASE WHEN test_type='full'         THEN 1 END)                  AS test_count
        FROM speed_tests
        WHERE timestamp > ?
        GROUP BY DATE(timestamp)
        ORDER BY day
    """, (cutoff,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/devices")
def api_devices():
    conn        = get_db()
    latest_scan = conn.execute(
        "SELECT MAX(scan_time) AS latest FROM network_devices"
    ).fetchone()["latest"]

    if not latest_scan:
        conn.close()
        return jsonify([])

    devices = conn.execute(
        "SELECT * FROM network_devices WHERE scan_time = ?", (latest_scan,)
    ).fetchall()
    conn.close()
    return jsonify({"scan_time": latest_scan, "devices": [dict(d) for d in devices]})


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    global config
    if request.method == "POST":
        updates = request.json or {}
        config.update(updates)
        save_config(config)
        return jsonify({"ok": True, "config": config})
    return jsonify(config)

# ──────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 55)
    print("  🌐  Internet Speed Monitor")
    print(f"  📊  Dashboard → http://localhost:{config['port']}")
    print("=" * 55)

    init_db()

    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(run_ping_check,  "interval",
                      minutes=config["ping_interval_minutes"],
                      id="ping",    next_run_time=datetime.now())
    scheduler.add_job(run_speed_test,  "interval",
                      minutes=config["speed_test_interval_minutes"],
                      id="speed",   next_run_time=datetime.now())
    scheduler.add_job(run_device_scan, "interval", minutes=15,
                      id="devices", next_run_time=datetime.now())
    scheduler.add_job(cleanup_old_data,"interval", hours=24,
                      id="cleanup")
    scheduler.start()

    print(f"  ⏰  Monitoring window : {config['monitor_start_hour']:02d}:00 – {config['monitor_end_hour']:02d}:00")
    print(f"  🐢  Low speed flag    : below {config['low_speed_threshold_mbps']} Mbps")
    print(f"  🏓  Ping check every  : {config['ping_interval_minutes']} min")
    print(f"  🔁  Speed test every  : {config['speed_test_interval_minutes']} min")
    print(f"  🗄️   History kept for  : {config['history_days']} days")
    print()
    print("  Press Ctrl+C to stop.\n")

    app.run(host="127.0.0.1", port=config["port"], debug=False, use_reloader=False)
"""
AI Audit Tracker - Personal version (Windows)

Captures active application, window title, and browser URL every 30 seconds
to a local SQLite database. Designed to run quietly in the background for
a week, after which you run report.py to generate your personal AI audit.

Privacy notes:
- All data stored locally in tracker.db (SQLite file in same folder)
- Captures: app name, window title, browser domain (not full URL), timestamp
- Does NOT capture: keystrokes, screenshots, clipboard, file contents
- You can inspect or delete tracker.db at any time

Setup:
    pip install pywin32 psutil uiautomation

Run:
    python tracker.py

Stop:
    Ctrl+C (data is saved continuously)
"""

import sqlite3
import time
import os
import sys
from datetime import datetime
from urllib.parse import urlparse

# Platform check
if sys.platform != "win32":
    print("This tracker is Windows-only in v1. macOS version coming later.")
    sys.exit(1)

try:
    import win32gui
    import win32process
    import psutil
except ImportError:
    print("Missing dependencies. Run: pip install pywin32 psutil uiautomation")
    sys.exit(1)

# Optional - only needed for browser URL extraction
try:
    import uiautomation as auto
    HAS_UIAUTOMATION = True
except ImportError:
    HAS_UIAUTOMATION = False
    print("Note: uiautomation not installed. Browser URLs won't be captured.")
    print("      Install with: pip install uiautomation")

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")
SAMPLE_INTERVAL_SECONDS = 30

BROWSERS = {"chrome.exe", "firefox.exe", "msedge.exe", "brave.exe", "opera.exe", "arc.exe"}


def init_db():
    """Create the database and events table if they don't exist."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            app_name TEXT,
            window_title TEXT,
            browser_domain TEXT,
            idle_seconds INTEGER
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_timestamp ON events(timestamp)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_app ON events(app_name)")
    conn.commit()
    conn.close()


def get_active_window_info():
    """Return (app_name, window_title) for the currently focused window."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        if hwnd == 0:
            return None, None

        window_title = win32gui.GetWindowText(hwnd)
        _, pid = win32process.GetWindowThreadProcessId(hwnd)

        try:
            process = psutil.Process(pid)
            app_name = process.name().lower()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            app_name = "unknown"

        return app_name, window_title
    except Exception:
        return None, None


def get_browser_domain(app_name, window_title):
    """Try to extract the domain from the browser's address bar. Returns None on failure."""
    if not HAS_UIAUTOMATION or app_name not in BROWSERS:
        return None

    # Fallback: parse domain hints from window title (works for many sites)
    # Most browsers format titles as "Page Title - Site Name - Browser"
    # This is imperfect but avoids the UI Automation overhead on every sample
    try:
        # Try UI Automation for the actual URL
        window = auto.GetForegroundControl()
        if window:
            # Look for the address bar edit control
            edit = window.EditControl()
            if edit.Exists(0.5):
                url = edit.GetValuePattern().Value
                if url:
                    if not url.startswith(("http://", "https://")):
                        url = "https://" + url
                    parsed = urlparse(url)
                    return parsed.netloc.lower().replace("www.", "")
    except Exception:
        pass

    return None


def get_idle_seconds():
    """Return how many seconds since the last user input."""
    try:
        import ctypes
        from ctypes import wintypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
        ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
        millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
        return millis // 1000
    except Exception:
        return 0


def record_event(conn, app_name, window_title, browser_domain, idle_seconds):
    c = conn.cursor()
    c.execute("""
        INSERT INTO events (timestamp, app_name, window_title, browser_domain, idle_seconds)
        VALUES (?, ?, ?, ?, ?)
    """, (datetime.utcnow().isoformat(), app_name, window_title, browser_domain, idle_seconds))
    conn.commit()


def main():
    init_db()
    conn = sqlite3.connect(DB_PATH)

    print(f"AI Audit Tracker started.")
    print(f"Database: {DB_PATH}")
    print(f"Sampling every {SAMPLE_INTERVAL_SECONDS} seconds.")
    print(f"Press Ctrl+C to stop (data is saved continuously).")
    print()

    sample_count = 0
    try:
        while True:
            app_name, window_title = get_active_window_info()
            idle = get_idle_seconds()

            # Skip sampling if user has been idle for >2 minutes (they stepped away)
            if idle > 120:
                time.sleep(SAMPLE_INTERVAL_SECONDS)
                continue

            browser_domain = None
            if app_name and app_name in BROWSERS:
                browser_domain = get_browser_domain(app_name, window_title)

            if app_name:
                record_event(conn, app_name, window_title, browser_domain, idle)
                sample_count += 1

                if sample_count % 20 == 0:
                    print(f"  [{datetime.now().strftime('%H:%M:%S')}] {sample_count} samples | current: {app_name}")

            time.sleep(SAMPLE_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print(f"\nStopped. Total samples recorded this session: {sample_count}")
        print(f"Run 'python report.py' after a week to generate your audit.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

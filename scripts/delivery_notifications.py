"""Local macOS upload notifications; no network calls and no per-tick alerts."""
import json
import subprocess
from datetime import datetime, timezone

SCRIPT = '''on run argv
    display notification (item 2 of argv) with title (item 1 of argv)
end run
'''


def submit(title, message):
    # Arguments are data, never interpolated AppleScript or shell code.
    subprocess.run(['/usr/bin/osascript', '-e', SCRIPT, title, message],
                   check=True, capture_output=True, text=True, timeout=10)
    return 'submitted_to_macos'  # Focus/notification settings can suppress the banner.


def notify_once(store, cfg, key, title, message):
    if not cfg.get('desktop_delivery', {}).get('notifications', {}).get('enabled', False):
        return 'disabled'
    with store.connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS delivery_notifications(key TEXT PRIMARY KEY, created TEXT, status TEXT, body TEXT)')
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM delivery_notifications WHERE key=?', (key,)).fetchone():
            return 'duplicate'
        c.execute('INSERT INTO delivery_notifications VALUES(?,?,?,?)',
                  (key, datetime.now(timezone.utc).isoformat(), 'attempted', json.dumps({'title':title,'message':message})))
    try:
        status = submit(title, message)
    except (OSError, subprocess.SubprocessError):
        status = 'notification_failed'  # A notification failure must not break delivery.
    with store.connect() as c:
        c.execute('UPDATE delivery_notifications SET status=? WHERE key=?', (status,key))
    return status

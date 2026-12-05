import sqlite3
import time
from pathlib import Path

DB_PATH = Path("data/bot.sqlite3")

def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            language TEXT, joined_at INTEGER NOT NULL, last_seen INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS blacklist(user_id INTEGER PRIMARY KEY, added_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS channels(channel TEXT PRIMARY KEY, added_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        db.execute("INSERT OR IGNORE INTO settings(key,value) VALUES('force_sub','0')")
        db.commit()

def touch_user(user_id, username, first_name):
    now=int(time.time())
    with connect() as db:
        row=db.execute("SELECT language FROM users WHERE user_id=?",(user_id,)).fetchone()
        if row:
            db.execute("UPDATE users SET username=?,first_name=?,last_seen=? WHERE user_id=?",
                       (username,first_name,now,user_id))
        else:
            db.execute("INSERT INTO users VALUES(?,?,?,?,?,?)",
                       (user_id,username,first_name,None,now,now))
        db.commit()
        return row["language"] if row else None

def set_language(user_id, language):
    with connect() as db:
        db.execute("UPDATE users SET language=? WHERE user_id=?",(language,user_id)); db.commit()

def get_language(user_id):
    with connect() as db:
        row=db.execute("SELECT language FROM users WHERE user_id=?",(user_id,)).fetchone()
        return row["language"] if row and row["language"] else None

def is_blocked(user_id):
    with connect() as db:
        return db.execute("SELECT 1 FROM blacklist WHERE user_id=?",(user_id,)).fetchone() is not None

def add_block(user_id):
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO blacklist VALUES(?,?)",(user_id,int(time.time()))); db.commit()

def remove_block(user_id):
    with connect() as db:
        db.execute("DELETE FROM blacklist WHERE user_id=?",(user_id,)); db.commit()

def blocked_users():
    with connect() as db: return db.execute("SELECT user_id FROM blacklist ORDER BY added_at DESC").fetchall()

def user_stats(active_minutes=10):
    now=int(time.time())
    with connect() as db:
        total=db.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        active=db.execute("SELECT COUNT(*) n FROM users WHERE last_seen>=?",(now-active_minutes*60,)).fetchone()["n"]
        users=db.execute("SELECT user_id,username,first_name FROM users ORDER BY last_seen DESC LIMIT 40").fetchall()
        return total,active,users

def all_user_ids():
    with connect() as db: return [r["user_id"] for r in db.execute("SELECT user_id FROM users")]

def add_channel(channel):
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO channels VALUES(?,?)",(channel,int(time.time()))); db.commit()

def remove_channel(channel):
    with connect() as db: db.execute("DELETE FROM channels WHERE channel=?",(channel,)); db.commit()

def get_channels():
    with connect() as db: return [r["channel"] for r in db.execute("SELECT channel FROM channels ORDER BY added_at")]

def force_sub_enabled():
    with connect() as db:
        row=db.execute("SELECT value FROM settings WHERE key='force_sub'").fetchone()
        return bool(row and row["value"]=="1")

def set_force_sub(enabled):
    with connect() as db:
        db.execute("UPDATE settings SET value=? WHERE key='force_sub'",("1" if enabled else "0",)); db.commit()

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
        CREATE TABLE IF NOT EXISTS support_daily(
            user_id INTEGER NOT NULL, day TEXT NOT NULL, requests INTEGER NOT NULL DEFAULT 0,
            photos INTEGER NOT NULL DEFAULT 0, videos INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(user_id,day)
        );
        CREATE TABLE IF NOT EXISTS moderation(
            user_id INTEGER PRIMARY KEY, warnings INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS qr_files(
            token TEXT PRIMARY KEY, file_name TEXT NOT NULL, expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS media_archive(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL, username TEXT, first_name TEXT,
            uploaded_at TEXT NOT NULL, media_type TEXT NOT NULL, file_id TEXT NOT NULL,
            file_unique_id TEXT, file_name TEXT, mime_type TEXT, file_size INTEGER,
            source_chat_id INTEGER, source_message_id INTEGER,
            archive_chat_id INTEGER, archive_message_id INTEGER,
            original_caption TEXT, status TEXT NOT NULL DEFAULT 'pending'
        );
        CREATE INDEX IF NOT EXISTS idx_media_archive_user_date
            ON media_archive(user_id, uploaded_at);
        CREATE TABLE IF NOT EXISTS media_archive_topics(
            user_id INTEGER PRIMARY KEY,
            message_thread_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL
        );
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
            db.execute("UPDATE media_archive SET username=?,first_name=? WHERE user_id=?",
                       (f"@{username}" if username else "—", first_name, user_id))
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


def support_usage(user_id, day):
    with connect() as db:
        row = db.execute(
            "SELECT requests,photos,videos FROM support_daily WHERE user_id=? AND day=?",
            (user_id, day)
        ).fetchone()
        return dict(row) if row else {"requests": 0, "photos": 0, "videos": 0}


def add_support_request(user_id, day):
    with connect() as db:
        db.execute(
            """INSERT INTO support_daily(user_id,day,requests) VALUES(?,?,1)
               ON CONFLICT(user_id,day) DO UPDATE SET requests=requests+1""",
            (user_id, day)
        )
        db.commit()


def add_support_media(user_id, day, kind, amount=1):
    if kind not in ("photos", "videos"):
        return
    with connect() as db:
        db.execute(
            """INSERT INTO support_daily(user_id,day,requests,photos,videos)
               VALUES(?,?,0,0,0)
               ON CONFLICT(user_id,day) DO NOTHING""",
            (user_id, day)
        )
        db.execute(
            f"UPDATE support_daily SET {kind}={kind}+? WHERE user_id=? AND day=?",
            (amount, user_id, day)
        )
        db.commit()


def add_moderation_warning(user_id):
    with connect() as db:
        db.execute(
            """INSERT INTO moderation(user_id,warnings) VALUES(?,1)
               ON CONFLICT(user_id) DO UPDATE SET warnings=warnings+1""",
            (user_id,)
        )
        db.commit()
        return db.execute(
            "SELECT warnings FROM moderation WHERE user_id=?", (user_id,)
        ).fetchone()["warnings"]

def store_qr_file(token, file_name, expires_at):
    with connect() as db:
        db.execute("INSERT INTO qr_files(token,file_name,expires_at,created_at) VALUES(?,?,?,?)",
                   (token,file_name,expires_at,int(time.time())))
        db.commit()


def get_qr_file(token):
    with connect() as db:
        row=db.execute("SELECT token,file_name,expires_at FROM qr_files WHERE token=?",(token,)).fetchone()
        return dict(row) if row else None


def delete_qr_file(token):
    with connect() as db:
        db.execute("DELETE FROM qr_files WHERE token=?",(token,)); db.commit()


def expired_qr_files(now=None):
    now=int(time.time()) if now is None else int(now)
    with connect() as db:
        rows=db.execute("SELECT token,file_name FROM qr_files WHERE expires_at<=?",(now,)).fetchall()
        return [dict(row) for row in rows]


def get_setting(key, default=None):
    with connect() as db:
        row=db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key, value):
    with connect() as db:
        db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
        db.commit()


def add_media_archive(user_id, username, first_name, uploaded_at, media_type,
                      file_id, file_unique_id=None, file_name=None, mime_type=None,
                      file_size=None, source_chat_id=None, source_message_id=None,
                      original_caption=None):
    """Create the permanent index row before copying media into Telegram."""
    with connect() as db:
        cur = db.execute(
            """INSERT INTO media_archive(
                user_id,username,first_name,uploaded_at,media_type,file_id,
                file_unique_id,file_name,mime_type,file_size,source_chat_id,
                source_message_id,original_caption,status
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'pending')""",
            (user_id,username,first_name,uploaded_at,media_type,file_id,
             file_unique_id,file_name,mime_type,file_size,source_chat_id,
             source_message_id,original_caption)
        )
        db.commit()
        return cur.lastrowid


def set_media_archive_message(archive_id, archive_chat_id, archive_message_id, status):
    with connect() as db:
        db.execute(
            """UPDATE media_archive SET archive_chat_id=?, archive_message_id=?, status=?
               WHERE id=?""",
            (archive_chat_id,archive_message_id,status,archive_id)
        )
        db.commit()


def media_archive_count(user_id):
    with connect() as db:
        return db.execute(
            "SELECT COUNT(*) FROM media_archive WHERE user_id=? AND status='saved'",
            (user_id,)
        ).fetchone()[0]


def media_archive_for_user(user_id, limit=100):
    with connect() as db:
        rows=db.execute(
            "SELECT * FROM media_archive WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id,limit)
        ).fetchall()
        return [dict(row) for row in rows]


def get_media_archive_topic(user_id):
    with connect() as db:
        row = db.execute(
            "SELECT message_thread_id FROM media_archive_topics WHERE user_id=?",
            (user_id,)
        ).fetchone()
        return row["message_thread_id"] if row else None


def set_media_archive_topic(user_id, message_thread_id):
    with connect() as db:
        db.execute(
            """INSERT INTO media_archive_topics(user_id,message_thread_id,created_at)
               VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET
               message_thread_id=excluded.message_thread_id""",
            (user_id, message_thread_id, int(time.time()))
        )
        db.commit()

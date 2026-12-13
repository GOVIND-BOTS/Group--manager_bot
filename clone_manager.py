import asyncio
from contextlib import contextmanager
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pyrogram import Client, filters
from pyrogram.errors import RPCError

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("BOT_DATA_DIR", str(BASE_DIR)))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = Path(os.getenv("CLONE_DB_PATH", str(DATA_DIR / "clones.sqlite3")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
ENCRYPTION_KEY = os.getenv("CLONE_ENCRYPTION_KEY", "").strip()
RUNNING = {}
TOKEN_RE = re.compile(r"^\d{5,}:[A-Za-z0-9_-]{25,}$")
MAX_TOTAL_CLONES = max(1, int(os.getenv("MAX_TOTAL_CLONES", "10")))
MAX_USER_CLONES = 3


@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clones (
                bot_id INTEGER PRIMARY KEY,
                owner_id INTEGER NOT NULL,
                username TEXT NOT NULL,
                encrypted_token BLOB NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _cipher():
    if not ENCRYPTION_KEY:
        raise RuntimeError("CLONE_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(ENCRYPTION_KEY.encode())
    except Exception as exc:
        raise RuntimeError("CLONE_ENCRYPTION_KEY is invalid. Generate a Fernet key and set it in Railway.") from exc


def _spawn(bot_id, owner_id, token):
    existing = RUNNING.get(bot_id)
    if existing and existing.poll() is None:
        return True
    env = os.environ.copy()
    env["BOT_TOKEN"] = token
    env["OWNER_ID"] = str(owner_id)
    env["BOT_INSTANCE_ID"] = str(bot_id)
    env["BOT_IS_CLONE"] = "1"
    env["CLONE_CHILD"] = "1"
    process = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "bot.py")],
        cwd=str(BASE_DIR),
        env=env,
        stdout=None,
        stderr=None,
    )
    RUNNING[bot_id] = process
    return True


async def start_saved_clones():
    if not ENCRYPTION_KEY:
        print("[CLONE] CLONE_ENCRYPTION_KEY missing; clone startup is disabled.")
        return
    cipher = _cipher()
    with _db() as conn:
        rows = conn.execute(
            "SELECT bot_id, owner_id, encrypted_token FROM clones"
        ).fetchall()
    for bot_id, owner_id, encrypted in rows:
        try:
            token = cipher.decrypt(encrypted).decode()
            _spawn(int(bot_id), int(owner_id), token)
            await asyncio.sleep(0.4)
        except (InvalidToken, ValueError, OSError) as exc:
            print(f"[CLONE] Could not restore bot {bot_id}: {type(exc).__name__}")


async def stop_all_clones():
    for bot_id, process in list(RUNNING.items()):
        if process.poll() is None:
            process.terminate()
            try:
                await asyncio.to_thread(process.wait, 8)
            except subprocess.TimeoutExpired:
                process.kill()
        RUNNING.pop(bot_id, None)


def register_clone_handlers(app: Client, api_id: int, api_hash: str):
    @app.on_message(filters.private & filters.command("clone"))
    async def clone_help(_, message):
        if not ENCRYPTION_KEY:
            return await message.reply_text(
                "Clone system is not configured yet. The owner must set CLONE_ENCRYPTION_KEY in Railway."
            )
        await message.reply_text(
            "🤖 <b>PERSONAL BOT CLONE</b>\n\n"
            "1. Open @BotFather and create your own bot.\n"
            "2. Copy its HTTP API token.\n"
            "3. Send <code>/addclone YOUR_BOT_TOKEN</code> here.\n"
            "4. Your token message will be deleted after verification.\n\n"
            "Use /myclones to view your bots and /stopclone BOT_ID to stop one.\n"
            "Never share your bot token with anyone.",
            parse_mode="html",
        )

    @app.on_message(filters.private & filters.command("addclone"))
    async def add_clone(_, message):
        if not ENCRYPTION_KEY:
            return await message.reply_text("Clone system is unavailable: encryption key is not configured.")
        if not message.from_user:
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) != 2 or not TOKEN_RE.fullmatch(parts[1].strip()):
            return await message.reply_text("Usage: /addclone YOUR_BOTFATHER_TOKEN")
        token = parts[1].strip()
        try:
            await message.delete()
        except RPCError:
            pass

        status = await message.reply_text("🔐 Verifying your bot token securely...")
        verifier = Client(
            f"clone_verify_{message.from_user.id}",
            api_id=api_id,
            api_hash=api_hash,
            bot_token=token,
            in_memory=True,
        )
        try:
            await verifier.start()
            bot = await verifier.get_me()
            if not bot.is_bot:
                raise ValueError("The supplied account is not a bot.")
        except Exception as exc:
            try:
                await verifier.stop()
            except Exception:
                pass
            return await status.edit_text(
                f"❌ Token verification failed: {type(exc).__name__}. Create a new token with @BotFather and try again."
            )
        finally:
            try:
                if verifier.is_connected:
                    await verifier.stop()
            except Exception:
                pass

        with _db() as conn:
            existing = conn.execute("SELECT owner_id FROM clones WHERE bot_id=?", (bot.id,)).fetchone()
            if existing:
                return await status.edit_text("This bot is already registered in the clone manager.")
            count = conn.execute("SELECT COUNT(*) FROM clones WHERE owner_id=?", (message.from_user.id,)).fetchone()[0]
            total = conn.execute("SELECT COUNT(*) FROM clones").fetchone()[0]
            if count >= MAX_USER_CLONES:
                return await status.edit_text(f"You can register up to {MAX_USER_CLONES} personal bots.")
            if total >= MAX_TOTAL_CLONES:
                return await status.edit_text(f"The service currently supports {MAX_TOTAL_CLONES} active personal bots. Ask the bot owner to raise MAX_TOTAL_CLONES in Railway.")
            encrypted = _cipher().encrypt(token.encode())
            conn.execute(
                "INSERT INTO clones (bot_id, owner_id, username, encrypted_token) VALUES (?, ?, ?, ?)",
                (bot.id, message.from_user.id, bot.username or str(bot.id), encrypted),
            )
            conn.commit()
        try:
            _spawn(bot.id, message.from_user.id, token)
        except Exception as exc:
            with _db() as conn:
                conn.execute("DELETE FROM clones WHERE bot_id=?", (bot.id,))
                conn.commit()
            return await status.edit_text(f"❌ Could not start your bot: {type(exc).__name__}")
        await status.edit_text(
            f"✅ Your bot @{bot.username} has been added and is starting.\n\n"
            "Add it to your group, promote it as admin, then use /settings in that group."
        )

    @app.on_message(filters.private & filters.command("myclones"))
    async def my_clones(_, message):
        if not message.from_user:
            return
        with _db() as conn:
            rows = conn.execute(
                "SELECT bot_id, username FROM clones WHERE owner_id=? ORDER BY created_at",
                (message.from_user.id,),
            ).fetchall()
        if not rows:
            return await message.reply_text("You have no personal bots yet. Use /clone to get started.")
        lines = ["🤖 <b>YOUR PERSONAL BOTS</b>"]
        for bot_id, username in rows:
            process = RUNNING.get(bot_id)
            state = "RUNNING" if process and process.poll() is None else "STOPPED"
            lines.append(f"• @{username} — <code>{bot_id}</code> — {state}")
        await message.reply_text("\n".join(lines), parse_mode="html")

    @app.on_message(filters.private & filters.command("stopclone"))
    async def stop_clone(_, message):
        if not message.from_user:
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            return await message.reply_text("Usage: /stopclone BOT_ID")
        target = parts[1].strip().lstrip("@")
        with _db() as conn:
            if target.isdigit():
                row = conn.execute(
                    "SELECT bot_id FROM clones WHERE bot_id=? AND owner_id=?",
                    (int(target), message.from_user.id),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT bot_id FROM clones WHERE username=? AND owner_id=?",
                    (target, message.from_user.id),
                ).fetchone()
            if not row:
                return await message.reply_text("That bot is not in your personal clone list.")
            bot_id = int(row[0])
            conn.execute("DELETE FROM clones WHERE bot_id=?", (bot_id,))
            conn.commit()
        process = RUNNING.pop(bot_id, None)
        if process and process.poll() is None:
            process.terminate()
            try:
                await asyncio.to_thread(process.wait, 8)
            except subprocess.TimeoutExpired:
                process.kill()
        await message.reply_text("🛑 Your bot has been stopped and removed from your clone list.")


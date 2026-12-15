"""Owner-controlled start/help/repository media and repository URL settings."""
from urllib.parse import urlsplit
import os

from pyrogram import filters
from pyrogram.types import InlineKeyboardMarkup

from storage import load_state, save_state
from ui import styled_button

STATE_KEY = "bot_presentation"
STATE = load_state(STATE_KEY, {"media": {}, "repo_url": ""})
WAITING = {}
FIELDS = {"start": "START PANEL", "help": "HELP PANEL", "repo": "REPOSITORY PANEL"}


def get_media(field):
    item = STATE.get("media", {}).get(field)
    return item if isinstance(item, dict) and item.get("file_id") else None


def get_repo_url():
    return (STATE.get("repo_url") or os.getenv("REPO_URL", "https://github.com/GOVIND-BOTS/Group--manager_bot")).strip()


def _save():
    save_state(STATE_KEY, STATE)


def _is_owner(user_id, owner_id):
    return bool(user_id and int(user_id) == int(owner_id))


def settings_keyboard():
    return InlineKeyboardMarkup([
        [styled_button("🟢 START IMAGE / VIDEO", callback_data="gmvar:set:start", style="success")],
        [styled_button("🔵 HELP IMAGE / VIDEO", callback_data="gmvar:set:help", style="primary")],
        [styled_button("🟣 REPO IMAGE / VIDEO", callback_data="gmvar:set:repo", style="primary")],
        [styled_button("♻️ RESET MEDIA", callback_data="gmvar:reset", style="danger")],
        [styled_button("✖ CLOSE", callback_data="gmvar:close", style="danger")],
    ])


def reset_keyboard():
    return InlineKeyboardMarkup([
        [styled_button("START", callback_data="gmvar:reset:start", style="success")],
        [styled_button("HELP", callback_data="gmvar:reset:help")],
        [styled_button("REPO", callback_data="gmvar:reset:repo")],
        [styled_button("⬅ BACK", callback_data="gmvar:back")],
    ])


def register_media_settings_handlers(app, owner_id):
    @app.on_message(filters.private & filters.command("addvar"))
    async def media_settings_command(client, message):
        if not message.from_user or not _is_owner(message.from_user.id, owner_id):
            return await message.reply_text("Only the bot owner can change presentation settings.")
        media = STATE.get("media", {})
        lines = ["🖼 BOT PRESENTATION SETTINGS", "", "Choose a panel, then send a photo or video."]
        for key, label in FIELDS.items():
            item = media.get(key)
            lines.append(f"{label}: {item.get('type', 'CUSTOM').upper() if item else 'DEFAULT'}")
        lines.extend(["", "Set repository URL with /setrepo https://github.com/owner/repository"])
        await message.reply_text("\n".join(lines), reply_markup=settings_keyboard())

    @app.on_message(filters.private & filters.command("setrepo"))
    async def set_repo_command(client, message):
        if not message.from_user or not _is_owner(message.from_user.id, owner_id):
            return await message.reply_text("Only the bot owner can change the repository URL.")
        args = (message.text or "").split(maxsplit=1)
        if len(args) < 2:
            return await message.reply_text("Usage: /setrepo https://github.com/owner/repository")
        url = args[1].strip()
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc.lower() not in ("github.com", "www.github.com") or len(parsed.path.strip("/").split("/")) < 2:
            return await message.reply_text("Send a valid GitHub repository URL.")
        STATE["repo_url"] = url.rstrip("/")
        _save()
        await message.reply_text("✅ Repository URL saved. The REPO button will use this link.")

    @app.on_callback_query(filters.regex(r"^gmvar:"))
    async def media_settings_callback(client, query):
        if not query.from_user or not _is_owner(query.from_user.id, owner_id):
            return await query.answer("Only the bot owner can change these settings.", show_alert=True)
        parts = query.data.split(":")
        action = parts[1]
        if action == "close":
            WAITING.pop(int(query.from_user.id), None)
            await query.message.delete()
            return await query.answer()
        if action == "set" and len(parts) == 3 and parts[2] in FIELDS:
            WAITING[int(query.from_user.id)] = parts[2]
            await query.answer("Send a photo or video.")
            return await query.message.reply_text(f"Send the {FIELDS[parts[2]]} as a photo or video. Send /cancel to stop.")
        if action == "reset" and len(parts) == 2:
            await query.answer()
            return await query.message.edit_text("Choose which media to reset.", reply_markup=reset_keyboard())
        if action == "reset" and len(parts) == 3 and parts[2] in FIELDS:
            STATE.setdefault("media", {}).pop(parts[2], None)
            _save()
            await query.answer("Default media restored.")
            return await query.message.edit_text("✅ Media reset. Use /addvar to manage settings.", reply_markup=settings_keyboard())
        if action == "back":
            await query.answer()
            return await query.message.edit_text("BOT PRESENTATION SETTINGS", reply_markup=settings_keyboard())
        await query.answer("Unknown setting.", show_alert=True)

    @app.on_message(filters.private & filters.command("cancel"))
    async def cancel_media_setting(client, message):
        if message.from_user:
            WAITING.pop(int(message.from_user.id), None)
            await message.reply_text("Media setup cancelled.")

    @app.on_message(filters.private & (filters.photo | filters.video), group=7)
    async def receive_media(client, message):
        if not message.from_user:
            return
        field = WAITING.get(int(message.from_user.id))
        if field not in FIELDS:
            return
        if not _is_owner(message.from_user.id, owner_id):
            WAITING.pop(int(message.from_user.id), None)
            return
        media_type = "video" if message.video else "photo"
        file_id = message.video.file_id if message.video else message.photo[-1].file_id
        STATE.setdefault("media", {})[field] = {"file_id": file_id, "type": media_type}
        _save()
        WAITING.pop(int(message.from_user.id), None)
        await message.reply_text(f"✅ {FIELDS[field]} {media_type.upper()} saved. Use /addvar to manage other panels.")

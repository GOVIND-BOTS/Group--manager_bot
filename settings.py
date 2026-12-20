import asyncio
import html
import json
import logging
import os
import re
import shlex
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
from pathlib import Path

from pyrogram import filters
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ChatPermissions
from pyrogram.errors import RPCError

from ui import styled_button, reply_styled, stylize_text
from storage import load_state, save_state

LOGGER = logging.getLogger(__name__)
DATA_DIR = Path(os.getenv("BOT_DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
INSTANCE_ID = re.sub(r"[^A-Za-z0-9_-]", "_", os.getenv("BOT_INSTANCE_ID", "main"))
STORE = DATA_DIR / f"group_settings_{INSTANCE_ID}.json"
WELCOME_STORE = DATA_DIR / f"welcome_settings_{INSTANCE_ID}.json"
_CACHE = {}
_FLOOD = defaultdict(deque)
_REPEAT = defaultdict(lambda: deque())

# Group Help-inspired categories. Every toggle is stored separately per group.
CATEGORIES = {
    "regulation": ("📜 Regulation", [
        ("delete_commands", "Delete commands"),
        ("lock_forward", "Forwarded messages"),
        ("lock_polls", "Polls"),
        ("lock_contacts", "Contacts"),
        ("lock_location", "Locations"),
        ("lock_service", "Join/leave notices"),
    ]),
    "antispam": ("📨 Anti-Spam", [
        ("anti_spam", "Repeated messages"),
        ("anti_flood", "Message flooding"),
        ("anti_bot", "New bot accounts"),
    ]),
    "welcome": ("💬 Welcome", [("welcome", "Welcome messages")]),
    "antiflood": ("🌊 Anti-Flood", [("anti_flood", "Flood protection")]),
    "goodbye": ("👋 Goodbye", [("goodbye", "Goodbye messages")]),
    "alphabets": ("🔤 Alphabets", [("anti_caps", "Excessive CAPS")]),
    "checks": ("🧹 Checks", [
        ("check_links", "Telegram links in bio"),
        ("anti_spam", "Repeated messages"),
    ]),
    "blocks": ("🔒 Blocks", [
        ("lock_links", "Links"),
        ("lock_forward", "Forwarded messages"),
        ("lock_polls", "Polls"),
    ]),
    "media": ("📸 Media", [
        ("block_photos", "Photos"),
        ("block_videos", "Videos"),
        ("block_stickers", "Stickers"),
        ("block_gifs", "GIFs"),
        ("block_voice", "Voice messages"),
        ("block_documents", "Documents"),
    ]),
    "link": ("🔗 Link", [
        ("lock_links", "Block links"),
        ("allow_group_links", "Allow Telegram group links"),
    ]),
    "deleting": ("🗑 Deleting Messages", [
        ("delete_commands", "Delete commands"),
        ("delete_service", "Delete service messages"),
    ]),
    "other": ("▶️ Other", [
        ("anti_caps", "Anti-CAPS"),
        ("anti_bot", "Block newly added bots"),
    ]),
}

def _load():
    try:
        value = json.loads(STORE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}

_CACHE = load_state("group_settings", _load())

def _save():
    temp = STORE.with_suffix(".tmp")
    temp.write_text(json.dumps(_CACHE, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STORE)
    save_state("group_settings", _CACHE)


def _load_welcome():
    try:
        data = json.loads(WELCOME_STORE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


_WELCOME = load_state("welcome_settings", _load_welcome())

# Per-group word and phrase moderation list.
_BLOCKLIST = load_state("group_blocklists", {})


def _save_welcome():
    temp = WELCOME_STORE.with_suffix(".tmp")
    temp.write_text(json.dumps(_WELCOME, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(WELCOME_STORE)
    save_state("welcome_settings", _WELCOME)


def _welcome_config(chat_id):
    return _WELCOME.setdefault(str(chat_id), {
        "text": "👋 Welcome {mention} to {chat}!",
        "photo": None,
        "button_text": None,
        "button_url": None,
        "buttons": [],
    })


def _valid_http_url(value):
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit((value or "").strip())
        return parsed.scheme in ("https", "http") and bool(parsed.netloc)
    except ValueError:
        return False


def _welcome_keyboard(chat_id):
    config = _welcome_config(chat_id)
    buttons = config.get("buttons") or []
    if not buttons and config.get("button_text") and _valid_http_url(config.get("button_url")):
        buttons = [{"text": config["button_text"], "url": config["button_url"]}]
    rows = [
        [styled_button(item["text"][:64], url=item["url"], style="primary")]
        for item in buttons if item.get("text") and _valid_http_url(item.get("url"))
    ]
    return InlineKeyboardMarkup(rows) if rows else None


def _welcome_panel(chat_id):
    config = _welcome_config(chat_id)
    image_state = "SET" if config.get("photo") else "NOT SET"
    button_state = f"{len(config.get('buttons', []))} SET" if config.get("buttons") else ("SET" if config.get("button_text") else "NOT SET")
    return (
        "👋 <b>WELCOME CUSTOMIZATION</b>\n\n"
        f"<b>Message:</b> {config.get('text', '')}\n"
        f"<b>Welcome image:</b> {image_state}\n"
        f"<b>Welcome button:</b> {button_state}\n\n"
        "<b>Commands:</b>\n"
        "• /setwelcome Your welcome text\n"
        "• Reply to a photo with /setwelcomeimage\n"
        "• /setwelcomebutton Button name | https://example.com\n"
        "• /clearwelcomeimage\n"
        "• /clearwelcomebutton\n\n"
        "Variables: {mention}, {name}, {username}, {id}, {chatname} (also {chat})"
    )




def _welcome_config_keyboard(chat_id):
    return InlineKeyboardMarkup([
        [styled_button("✏️ SET WELCOME MESSAGE", callback_data=f"gm:welcometip:message:{chat_id}")],
        [styled_button("🖼 SET WELCOME IMAGE", callback_data=f"gm:welcometip:image:{chat_id}")],
        [styled_button("➕ ADD WELCOME BUTTON", callback_data=f"gm:welcometip:button:{chat_id}")],
        [styled_button("🧹 CLEAR WELCOME IMAGE", callback_data=f"gm:welcometip:clearimage:{chat_id}", style="danger")],
        [styled_button("⬅ BACK TO SETTINGS", callback_data=f"gm:home:{chat_id}")],
    ])


def _welcome_tip(action):
    tips = {
        "message": "✏️ Set your welcome message with:\n/setwelcome 💙 Welcome {mention} to {chatname}!\n\nVariables: {mention}, {name}, {username}, {id}, {chatname} (or {chat}).",
        "image": "🖼 Send a photo in this group, reply to that photo with /setwelcomeimage. Use /clearwelcomeimage to remove it.",
        "button": "➕ Add a URL button with:\n/addwelcomebutton Rules | https://example.com\n\nYou can add up to 6 buttons. Use /clearwelcomebutton to remove them all.",
        "clearimage": "To remove the saved welcome image, send /clearwelcomeimage in this group.",
    }
    return tips.get(action, "Use /welcome to open the customization guide.")


def enabled(chat_id, key):
    return bool(_CACHE.get(str(chat_id), {}).get(key, key == "check_links"))

def _set(chat_id, key, value):
    _CACHE.setdefault(str(chat_id), {})[key] = bool(value)
    _save()


def set_enabled(chat_id, key, value):
    """Public per-group settings setter for feature modules."""
    _set(chat_id, key, value)

_ADMIN_CACHE = {}
_ADMIN_CACHE_TTL = 5.0


async def _is_admin(client, chat_id, user_id):
    """Short-lived admin cache avoids one Telegram API request per group message."""
    key = (chat_id, user_id)
    now = time.monotonic()
    cached = _ADMIN_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]
    try:
        member = await client.get_chat_member(chat_id, user_id)
        result = member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except RPCError:
        result = False
    if len(_ADMIN_CACHE) > 10000:
        expired = [item for item, value in _ADMIN_CACHE.items() if value[0] <= now]
        for item in expired[:5000]:
            _ADMIN_CACHE.pop(item, None)
        if len(_ADMIN_CACHE) > 10000:
            _ADMIN_CACHE.clear()
    _ADMIN_CACHE[key] = (now + _ADMIN_CACHE_TTL, result)
    return result

def _main_keyboard(chat_id):
    names = list(CATEGORIES.items())
    rows = []
    for i in range(0, len(names), 2):
        row = []
        for key, (label, _) in names[i:i+2]:
            row.append(styled_button(label, callback_data=f"gm:cat:{key}:{chat_id}"))
        rows.append(row)
    rows.append([
        styled_button("⚠ WARN LIMIT & DURATION", callback_data=f"gm:warnhelp:{chat_id}"),
    ])
    rows.append([
        styled_button("🖼 Welcome Customize", callback_data=f"gm:welcomehelp:{chat_id}"),
        styled_button("🔄 Refresh", callback_data=f"gm:home:{chat_id}"),
        styled_button("✖ Close", callback_data=f"gm:close:{chat_id}"),
    ])
    return InlineKeyboardMarkup(rows)

def _category_keyboard(chat_id, category):
    _, items = CATEGORIES[category]
    rows = []
    for key, label in items:
        state = enabled(chat_id, key)
        rows.append([styled_button(
            f"{'🟢' if state else '⚪'} {label}: {'ON' if state else 'OFF'}",
            callback_data=f"gm:toggle:{category}:{key}:{chat_id}",
        )])
    rows.append([
        styled_button("⬅ Back to Settings", callback_data=f"gm:home:{chat_id}"),
        styled_button("✖ Close", callback_data=f"gm:close:{chat_id}"),
    ])
    return InlineKeyboardMarkup(rows)

def _settings_text(chat_id):
    return (
        "⚙️ <b>GROUP SETTINGS</b>\n"
        f"Group ID: <code>{chat_id}</code>\n\n"
        "Select one of the settings that you want to change.\n"
        "<i>Each setting is saved separately for this group.</i>"
    )

def register_settings_handlers(app):
    async def _require_group_admin(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            await reply_styled(message, "Only group admins can manage these settings.")
            return False
        return True

    @app.on_message(filters.command("addblocklist") & filters.group)
    async def add_blocklist_word(client, message):
        if not await _require_group_admin(client, message):
            return
        raw = (message.text or "").partition(" ")[2].strip()
        try:
            parts = shlex.split(raw)
        except ValueError:
            return await reply_styled(message, 'Usage: /addblocklist "word or phrase" [reason]')
        if not parts:
            return await reply_styled(message, 'Usage: /addblocklist "word or phrase" [reason]')
        trigger = unicodedata.normalize("NFKC", parts[0]).casefold().strip()
        reason = " ".join(parts[1:]).strip() or "This word or phrase is not allowed in this group."
        if not trigger or len(trigger) > 80:
            return await reply_styled(message, "The blockword must be between 1 and 80 characters.")
        key = str(message.chat.id)
        entries = _BLOCKLIST.setdefault(key, [])
        if any(item.get("trigger") == trigger for item in entries):
            return await reply_styled(message, "That word or phrase is already in this group's blocklist.")
        entries.append({"trigger": trigger, "reason": reason[:200]})
        save_state("group_blocklists", _BLOCKLIST)
        await reply_styled(message, "Added <code>" + html.escape(trigger) + "</code> to this group's blocklist.")

    @app.on_message(filters.command(["blocklist", "blockwords"]) & filters.group)
    async def show_blocklist(client, message):
        if not await _require_group_admin(client, message):
            return
        entries = _BLOCKLIST.get(str(message.chat.id), [])
        if not entries:
            return await reply_styled(message, "This group has no blockwords configured.")
        lines = ["• <code>" + html.escape(item["trigger"]) + "</code>" for item in entries[:80]]
        await reply_styled(message, "<b>Group blocklist</b>\n" + "\n".join(lines))

    @app.on_message(filters.command("rmblocklist") & filters.group)
    async def remove_blocklist_word(client, message):
        if not await _require_group_admin(client, message):
            return
        raw = (message.text or "").partition(" ")[2].strip()
        try:
            parts = shlex.split(raw)
        except ValueError:
            parts = []
        trigger = unicodedata.normalize("NFKC", " ".join(parts)).casefold().strip()
        if not trigger:
            return await reply_styled(message, 'Usage: /rmblocklist "word or phrase"')
        key = str(message.chat.id)
        entries = _BLOCKLIST.get(key, [])
        kept = [item for item in entries if item.get("trigger") != trigger]
        if len(kept) == len(entries):
            return await reply_styled(message, "That word or phrase was not found.")
        _BLOCKLIST[key] = kept
        save_state("group_blocklists", _BLOCKLIST)
        await reply_styled(message, "Removed <code>" + html.escape(trigger) + "</code> from this group's blocklist.")

    @app.on_message(filters.command("clearblocklist") & filters.group)
    async def clear_blocklist(client, message):
        if not await _require_group_admin(client, message):
            return
        _BLOCKLIST[str(message.chat.id)] = []
        save_state("group_blocklists", _BLOCKLIST)
        await reply_styled(message, "This group's blocklist has been cleared.")

    @app.on_message(filters.command(["settings", "config"]) & filters.group)
    async def settings_command(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "❌ Only group admins can open settings.")
        await reply_styled(message, 
            _settings_text(message.chat.id),
            reply_markup=_main_keyboard(message.chat.id),
        )

    @app.on_callback_query(filters.regex(r"^gm:"))
    async def settings_callback(client, query):
        try:
            parts = query.data.split(":")
            action = parts[1]
            chat_id = int(parts[-1])
            if query.message.chat.id != chat_id:
                return await query.answer("This settings panel belongs to another group.", show_alert=True)
            if not query.from_user or not await _is_admin(client, chat_id, query.from_user.id):
                return await query.answer("Only group admins can change settings.", show_alert=True)

            if action == "welcomehelp":
                await query.message.edit_text(stylize_text(_welcome_panel(chat_id)), reply_markup=_welcome_config_keyboard(chat_id))
                return await query.answer()
            if action == "welcometip":
                tip_action = parts[2] if len(parts) > 2 else ""
                if tip_action == "clearimage":
                    _welcome_config(chat_id)["photo"] = None
                    _save_welcome()
                    tip = "Welcome image cleared."
                else:
                    tip = _welcome_tip(tip_action)
                await query.message.edit_text(stylize_text(tip), reply_markup=_welcome_config_keyboard(chat_id))
                return await query.answer()
            if action == "warnhelp":
                tip = (
                    "⚠️ WARNING SETTINGS\n\n"
                    "Set how many warnings trigger a ban:\n/setwarnlimit 3\n\n"
                    "Set how long warnings remain active:\n/setwarnduration 7d\n\n"
                    "Examples: 30m, 12h, 7d, 2w.\n"
                    "Use /warn (reply to a member), /warns and /unwarn.\n"
                    "Warnings reaching the configured limit trigger a ban."
                )
                await query.message.edit_text(stylize_text(tip), reply_markup=InlineKeyboardMarkup([
                    [styled_button("⬅ BACK TO SETTINGS", callback_data=f"gm:home:{chat_id}")]
                ]))
                return await query.answer()
            if action == "close":
                await query.message.delete()
                return await query.answer("Settings closed.")
            if action == "home":
                await query.message.edit_text(stylize_text(_settings_text(chat_id)), reply_markup=_main_keyboard(chat_id))
                return await query.answer()
            if action == "cat":
                category = parts[2]
                if category not in CATEGORIES:
                    return await query.answer("Unknown settings category.", show_alert=True)
                await query.message.edit_text(
                    stylize_text(f"⚙️ <b>{CATEGORIES[category][0]}</b>\n\nTap a setting to turn it ON or OFF."),
                    reply_markup=_category_keyboard(chat_id, category),
                )
                return await query.answer()
            if action == "toggle":
                category, key = parts[2], parts[3]
                if category not in CATEGORIES or key not in {x[0] for x in CATEGORIES[category][1]}:
                    return await query.answer("Invalid setting.", show_alert=True)
                _set(chat_id, key, not enabled(chat_id, key))
                await query.message.edit_reply_markup(_category_keyboard(chat_id, category))
                return await query.answer(f"{key.replace('_', ' ').title()}: {'ON' if enabled(chat_id, key) else 'OFF'}")
        except Exception:
            LOGGER.exception("Group settings callback failed")
            await query.answer("Unable to update settings. Please try again.", show_alert=True)


    @app.on_message(filters.command("welcome") & filters.group)
    async def welcome_config_command(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can configure welcome messages.")
        await reply_styled(message, _welcome_panel(message.chat.id), parse_mode="html", reply_markup=_welcome_config_keyboard(message.chat.id))

    @app.on_message(filters.command("setwelcome") & filters.group)
    async def set_welcome_text(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can change the welcome message.")
        value = (message.text or "").partition(" ")[2].strip()
        if not value:
            return await reply_styled(message, "Usage: /setwelcome Welcome {mention} to {chat}!")
        _welcome_config(message.chat.id)["text"] = value[:1000]
        _save_welcome()
        await reply_styled(message, "Welcome message saved. Use /welcome to view all customization options.")

    @app.on_message(filters.command("setwelcomeimage") & filters.group)
    async def set_welcome_image(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can change the welcome image.")
        replied = message.reply_to_message
        if not replied or not replied.photo:
            return await reply_styled(message, "Reply to a photo with /setwelcomeimage.")
        _welcome_config(message.chat.id)["photo"] = replied.photo.file_id
        _save_welcome()
        await reply_styled(message, "Welcome image saved.")

    @app.on_message(filters.command("clearwelcomeimage") & filters.group)
    async def clear_welcome_image(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can change the welcome image.")
        _welcome_config(message.chat.id)["photo"] = None
        _save_welcome()
        await reply_styled(message, "Welcome image cleared.")

    @app.on_message(filters.command("setwelcomebutton") & filters.group)
    async def set_welcome_button(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can add welcome buttons.")
        value = (message.text or "").partition(" ")[2]
        if "|" not in value:
            return await reply_styled(message, "Usage: /setwelcomebutton Button name | https://example.com")
        label, url = [part.strip() for part in value.split("|", 1)]
        if not label or len(label) > 64 or not _valid_http_url(url):
            return await reply_styled(message, "Enter a button name (max 64 chars) and a valid http(s) URL.")
        config = _welcome_config(message.chat.id)
        config["button_text"], config["button_url"] = label, url
        config["buttons"] = [{"text": label, "url": url}]
        _save_welcome()
        await reply_styled(message, "Welcome button saved. Use /addwelcomebutton to add more.")


    @app.on_message(filters.command("addwelcomebutton") & filters.group)
    async def add_welcome_button(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can add welcome buttons.")
        value = (message.text or "").partition(" ")[2]
        if "|" not in value:
            return await reply_styled(message, "Usage: /addwelcomebutton Button name | https://example.com")
        label, url = [part.strip() for part in value.split("|", 1)]
        if not label or len(label) > 64 or not _valid_http_url(url):
            return await reply_styled(message, "Enter a button name (max 64 chars) and a valid http(s) URL.")
        config = _welcome_config(message.chat.id)
        buttons = config.setdefault("buttons", [])
        if len(buttons) >= 6:
            return await reply_styled(message, "A maximum of 6 welcome buttons is allowed.")
        buttons.append({"text": label, "url": url})
        _save_welcome()
        await reply_styled(message, f"Welcome button added. Total: {len(buttons)}/6.")

    @app.on_message(filters.command("clearwelcomebutton") & filters.group)
    async def clear_welcome_button(client, message):
        if not message.from_user or not await _is_admin(client, message.chat.id, message.from_user.id):
            return await reply_styled(message, "Only group admins can remove welcome buttons.")
        config = _welcome_config(message.chat.id)
        config["button_text"], config["button_url"] = None, None
        config["buttons"] = []
        _save_welcome()
        await reply_styled(message, "All welcome buttons removed.")

    @app.on_message(filters.group & ~filters.service, group=10)
    async def enforce_group_settings(client, message):
        user = message.from_user
        if not user:
            return
        chat_id = message.chat.id
        if await _is_admin(client, chat_id, user.id):
            return

        text = message.text or message.caption or ""
        now = time.monotonic()
        key = (chat_id, user.id)

        if enabled(chat_id, "delete_commands") and message.text and message.text.startswith("/"):
            try: await message.delete()
            except RPCError: pass

        if enabled(chat_id, "lock_forward") and (message.forward_date or message.forward_from or message.forward_from_chat):
            try: await message.delete()
            except RPCError: pass
            return

        if enabled(chat_id, "lock_polls") and message.poll:
            try: await message.delete()
            except RPCError: pass
            return
        if enabled(chat_id, "lock_contacts") and message.contact:
            try: await message.delete()
            except RPCError: pass
            return
        if enabled(chat_id, "lock_location") and (message.location or message.venue):
            try: await message.delete()
            except RPCError: pass
            return

        media_key = None
        if message.photo: media_key = "block_photos"
        elif message.video: media_key = "block_videos"
        elif message.sticker: media_key = "block_stickers"
        elif message.animation: media_key = "block_gifs"
        elif message.voice or message.audio: media_key = "block_voice"
        elif message.document: media_key = "block_documents"
        if media_key and enabled(chat_id, media_key):
            try: await message.delete()
            except RPCError: pass
            return

        if text and enabled(chat_id, "lock_links") and re.search(r"(https?://|www\.|t\.me/|telegram\.me/)", text, re.I):
            if not (enabled(chat_id, "allow_group_links") and re.search(r"(t\.me/|telegram\.me/)", text, re.I)):
                try: await message.delete()
                except RPCError: pass
                return

        if text:
            normalized_text = unicodedata.normalize("NFKC", text).casefold()
            for entry in _BLOCKLIST.get(str(chat_id), []):
                trigger = entry.get("trigger", "")
                if not trigger:
                    continue
                pattern = r"(?<!\w)" + re.escape(trigger) + r"(?!\w)"
                if re.search(pattern, normalized_text, flags=re.IGNORECASE):
                    try:
                        await message.delete()
                        await client.send_message(
                            chat_id,
                            stylize_text("🚫 " + user.mention + ": message removed because it matched this group's blocklist."),
                        )
                    except RPCError:
                        pass
                    return

        if text and enabled(chat_id, "anti_caps"):
            letters = [x for x in text if x.isalpha()]
            if len(letters) > 12 and sum(x.isupper() for x in letters) / len(letters) > .75:
                try: await message.delete()
                except RPCError: pass
                return

        if enabled(chat_id, "anti_flood"):
            bucket = _FLOOD[key]
            bucket.append(now)
            while bucket and now - bucket[0] > 5: bucket.popleft()
            if len(bucket) >= 6:
                try:
                    await message.delete()
                    await client.restrict_chat_member(
                        chat_id, user.id,
                        ChatPermissions(can_send_messages=False),
                        until_date=datetime.now(timezone.utc) + timedelta(seconds=60),
                    )
                    await client.send_message(chat_id, stylize_text(f"🌊 {user.mention} muted for 1 minute (flood protection)."))
                except RPCError:
                    pass
                bucket.clear()
                return

        if text and enabled(chat_id, "anti_spam"):
            bucket = _REPEAT[key]
            bucket.append((now, text.casefold()))
            while bucket and now - bucket[0][0] > 10: bucket.popleft()
            if sum(1 for _, item in bucket if item == text.casefold()) >= 4:
                try: await message.delete()
                except RPCError: pass

    @app.on_message(filters.new_chat_members, group=11)
    async def welcome_new_members(client, message):
        if not enabled(message.chat.id, "welcome"):
            return
        for user in message.new_chat_members:
            if user.is_bot:
                continue
            try:
                config = _welcome_config(message.chat.id)
                template = config.get("text") or "👋 Welcome {mention} to {chat}!"
                # Replace every documented welcome variable with the actual Telegram values.
                import html
                first_name = user.first_name or "there"
                username = f"@{user.username}" if user.username else "No username"
                chat_name = message.chat.title or "our group"
                replacements = {
                    "{mention}": user.mention,
                    "{name}": html.escape(first_name),
                    "{username}": html.escape(username),
                    "{id}": str(user.id),
                    "{chatname}": html.escape(chat_name),
                    "{chat}": html.escape(chat_name),
                }
                caption = template
                for placeholder, replacement in replacements.items():
                    caption = caption.replace(placeholder, replacement)
                photo = config.get("photo")
                if photo:
                    await client.send_photo(message.chat.id, photo, caption=stylize_text(caption),
                        parse_mode=ParseMode.HTML, reply_markup=_welcome_keyboard(message.chat.id))
                else:
                    await client.send_message(message.chat.id, stylize_text(caption),
                        parse_mode=ParseMode.HTML, reply_markup=_welcome_keyboard(message.chat.id))
            except RPCError:
                pass

    @app.on_message(filters.new_chat_members, group=12)
    async def block_new_bots(client, message):
        if not enabled(message.chat.id, "anti_bot"):
            return
        for user in message.new_chat_members:
            if user.is_bot:
                try:
                    await client.ban_chat_member(message.chat.id, user.id)
                    await client.send_message(message.chat.id, "🤖 Blocked newly added bot: " + user.mention)
                except RPCError:
                    pass

    @app.on_message(filters.service, group=13)
    async def clean_service_messages(client, message):
        if not (enabled(message.chat.id, "delete_service") or enabled(message.chat.id, "lock_service")):
            return
        try:
            await message.delete()
        except RPCError:
            pass

    @app.on_message(filters.left_chat_member, group=11)
    async def goodbye_member(client, message):
        user = message.left_chat_member
        if not user or not enabled(message.chat.id, "goodbye"):
            return
        try:
            await reply_styled(message, f"👋 Goodbye {user.mention}!")
        except RPCError:
            pass

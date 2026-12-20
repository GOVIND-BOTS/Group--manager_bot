import asyncio
import sys
import html

if sys.version_info >= (3, 10):
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

import os
import re
import json
import secrets
import inspect
from urllib.parse import urlsplit
from pathlib import Path
from datetime import datetime, timezone

from pyrogram import Client, filters, idle
from pyrogram.types import InlineKeyboardMarkup, ChatPermissions, ChatPrivileges
from pyrogram.enums import ChatMemberStatus, ParseMode
from pyrogram.errors import ChatAdminRequired, UserAdminInvalid, RPCError, ButtonUrlInvalid

# ==================== BIO LINK WARN IMPORT ====================
from bio_link_warn import register_bio_link_handlers
from settings import register_settings_handlers
from media_settings import get_media, get_repo_url, register_media_settings_handlers
from ui import styled_button, reply_styled, stylize_text
from storage import load_state, save_state
# =============================================================

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))

OWNER_URL = os.getenv("OWNER_URL", "https://t.me/govind_official_mp13")
GROUP_URL = os.getenv("GROUP_URL", "https://t.me/yourgroup")
CHANNEL_URL = os.getenv("CHANNEL_URL", "https://t.me/yourchannel")
BOT_USERNAME = os.getenv("BOT_USERNAME", "").lstrip("@")

DATA_DIR = Path(os.getenv("BOT_DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
INSTANCE_ID = re.sub(r"[^A-Za-z0-9_-]", "_", os.getenv("BOT_INSTANCE_ID", "main"))
IS_CLONE = os.getenv("BOT_IS_CLONE", "0") == "1"
DATA_FILE = DATA_DIR / f"moderation_data_{INSTANCE_ID}.json"
WARN_DATA_FILE = DATA_DIR / f"warn_data_{INSTANCE_ID}.json"

if not all([API_ID, API_HASH, BOT_TOKEN, OWNER_ID]):
    raise RuntimeError(
        "Set API_ID, API_HASH, BOT_TOKEN and OWNER_ID environment variables."
    )

app = Client(
    "group_manager_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

_BOT_ME = None
_BOT_ME_LOCK = asyncio.Lock()


async def _get_bot_me():
    """Fetch bot identity once and reuse it for start/callback handlers."""
    global _BOT_ME
    if _BOT_ME is None:
        async with _BOT_ME_LOCK:
            if _BOT_ME is None:
                _BOT_ME = await app.get_me()
    return _BOT_ME


def load_data():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return {
            "global_bans": {str(x) for x in data.get("global_bans", [])},
            "global_mutes": {str(x) for x in data.get("global_mutes", [])}
        }
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {"global_bans": set(), "global_mutes": set()}


_LEGACY_DATA = load_data()
DATA = load_state("moderation_data", {
    "global_bans": sorted(_LEGACY_DATA["global_bans"]),
    "global_mutes": sorted(_LEGACY_DATA["global_mutes"]),
})
DATA = {
    "global_bans": set(DATA.get("global_bans", [])),
    "global_mutes": set(DATA.get("global_mutes", [])),
}


def save_data():
    DATA_FILE.write_text(
        json.dumps({
            "global_bans": sorted(DATA["global_bans"]),
            "global_mutes": sorted(DATA["global_mutes"])
        }, indent=2),
        encoding="utf-8"
    )
    save_state("moderation_data", {
        "global_bans": sorted(DATA["global_bans"]),
        "global_mutes": sorted(DATA["global_mutes"]),
    })


def _valid_button_url(value):
    """Return a Telegram-safe HTTP(S) URL, or None for blank/placeholders."""
    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            return None
        if parsed.hostname in ("t.me", "www.t.me", "telegram.me", "www.telegram.me"):
            path = parsed.path.strip("/")
            if not path or path.lower() in ("yourgroup", "yourchannel", "yourbot"):
                return None
        return value
    except ValueError:
        return None


HELP_HEADER = (
    "🍃 ˹TEAM ICC MANAGER BOT˼ — 𝐂ᴏᴍᴍᴀɴᴅ 𝐇ᴇʟᴘ\n\n"
    "👇 𝐒ᴇʟᴇᴄᴛ 𝐀 𝐂ᴀᴛᴇɢᴏʀʏ 𝐁ᴇʟᴏᴡ.\n"
    "𝐎ᴘᴇɴ 𝐀 𝐂ᴀᴛᴇɢᴏʀʏ, 𝐓ʜᴇɴ 𝐒ᴇʟᴇᴄᴛ 𝐀 𝐂ᴏᴍᴍᴀɴᴅ 𝐅ᴏʀ 𝐅ᴜʟʟ 𝐇ᴇʟᴘ.\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "✦ Commands are organized across multiple pages."
)
HELP_CATEGORIES = {
    "general": ("🍃 GENERAL & GROUP SETUP", [
        ("/clone", "Open the personal bot clone setup guide. Create your own bot with @BotFather, then register it privately with /addclone TOKEN."),
        ("/addclone", "Verify and start your personal bot. Send /addclone TOKEN in private; the token message is deleted and stored encrypted."),
        ("/myclones", "List your own personal bots and their running status."),
        ("/stopclone", "Stop and remove one of your personal bots using /stopclone BOT_ID."),
        ("/start", "Open the welcome panel. The bot greets you with a clickable mention and shows the main navigation buttons."),
        ("/help", "Open the interactive category-based command guide."),
        ("/commands", "Alias of /help."),
        ("/owner", "Show the GOVIND BOTS ICC OWNER panel and owner profile link."),
        ("/id", "Show your Telegram user ID and the current chat ID. Reply to a member to inspect their ID."),
        ("/settings", "Open the per-group interactive settings dashboard. Only group administrators can change settings."),
        ("/config", "Alias of /settings."),
    ]),
    "admin": ("👑 ADMIN MANAGEMENT", [
        ("/promote @user [title]", "Promote a member. Add a title after the username, or reply to a member with /promote [title]. Without a title, the rights panel opens."),
        ("/admin", "Alias of /promote. Reply to a member or use /admin @user [title]."),
        ("/demote @user", "Remove a member's administrator rights. You can also reply to their message with /demote."),
        ("/unadmin", "Alias of /demote. Reply to an administrator or use /unadmin @user."),
        ("/title [title]", "Set or clear an existing administrator's custom title by reply, or use /title @username [title]. Maximum 16 characters."),
    ]),
    "moderation": ("🛡 MODERATION", [
        ("/warn", "Add a warning to a member. Warnings expire after the configured duration; reaching the limit triggers a ban."),
        ("/unwarn", "Remove the most recent active warning from a member."),
        ("/warns", "Show a member's active warning count."),
        ("/setwarnlimit", "Set the number of warnings before the limit action. Example: /setwarnlimit 3."),
        ("/setwarnduration", "Set warning expiry. Example: /setwarnduration 7d (30m, 12h, 7d, 2w)."),
        ("/ban", "Reply to a member or use /ban @username [reason]. Removes the user from this group."),
        ("/unban", "Use /unban @username or reply to a user to remove their group ban."),
        ("/mute", "Reply to a user or use /mute @username. Restricts their messages and media."),
        ("/unmute", "Restores message permissions for a muted member."),
    ]),
    "global": ("🌍 GLOBAL MODERATION", [
        ("/gban", "Adds a user to the bot's global-ban list and bans them in this group. The list is enforced in groups where the bot is present."),
        ("/ungban", "Removes a user from the global-ban list. Use /unban separately to lift an existing group ban."),
        ("/gmute", "Adds a user to the global-mute list and mutes them in this group."),
        ("/ungmute", "Removes a user from the global-mute list. Use /unmute to restore their permissions in this group."),
    ]),
    "protection": ("🛡 GROUP PROTECTION", [
        ("/settings", "Opens the interactive per-group settings panel. Admins can configure anti-spam, anti-flood, links, media, welcome and other switches."),
        ("Anti-Spam", "Enable Repeated messages and Message flooding from Settings to delete spam and temporarily restrict flooders."),
        ("Link Protection", "Enable Links in Settings to remove messages containing links. Configure Telegram group-link exceptions separately."),
        ("Media Locks", "Use Settings → Media to block selected photos, videos, stickers, GIFs, voice messages or documents."),
    ]),
    "bio": ("🔎 BIO LINK PROTECTION", [
        ("/scanbio", "Opens a colored Bio Scanner panel. Toggle live bio-link checking ON/OFF or press SCAN NOW to scan current members. Admin-only."),
        ("/resetbiowarn", "Reply to a member's message with this command to reset their bio-link warning count. Admin-only."),
        ("Bio enforcement", "The Checks → Telegram links in bio switch controls live bio-link warning enforcement. The configured warning limit is 6."),
    ]),
    "welcome": ("👋 WELCOME & CLEANUP", [
        ("/welcome", "Open the welcome customization guide."),
        ("/setwelcome", "Set the welcome text. Supports {mention}, {name} and {chat}."),
        ("/setwelcomeimage", "Reply to a photo with this command to use it as the welcome image."),
        ("/setwelcomebutton", "Set the first welcome URL button. Example: /setwelcomebutton Rules | https://example.com."),
        ("/addwelcomebutton", "Add up to six welcome URL buttons. Example: /addwelcomebutton Rules | https://example.com."),
        ("/clearwelcomeimage", "Remove the saved welcome image."),
        ("/clearwelcomebutton", "Remove all custom welcome URL buttons."),
        ("Welcome", "Open /settings → Welcome and switch Welcome messages ON or OFF."),
        ("Goodbye", "Open /settings → Goodbye and switch Goodbye messages ON or OFF."),
        ("Service cleanup", "Open /settings → Regulation or Deleting Messages to configure join/leave and service-message cleanup."),
    ]),
    "permissions": ("🔐 REQUIRED PERMISSIONS", [
        ("Delete Messages", "Required for deleting spam, locked content, commands and service messages."),
        ("Ban Users", "Required for /ban, /unban, global ban enforcement, anti-bot bans and bio-link ban enforcement."),
        ("Restrict Members", "Required for /mute, /unmute and temporary anti-flood restrictions."),
        ("Manage Chat", "Not required for core moderation. Give only permissions needed by features you enable."),
    ]),
}
def help_main_keyboard():
    rows = []
    items = list(HELP_CATEGORIES.items())
    for i in range(0, len(items), 2):
        rows.append([
            styled_button(items[j][1][0], callback_data=f"icchelp:cat:{items[j][0]}")
            for j in range(i, min(i + 2, len(items)))
        ])
    rows.append([styled_button("🔐 BOT PERMISSIONS", callback_data="iccperm:show")])
    rows.append([
        styled_button("📋 GROUP SETTINGS GUIDE", callback_data="icchelp:cat:protection"),
        styled_button("👑 OWNER", url=OWNER_URL) if _valid_button_url(OWNER_URL) else styled_button("🏠 HOME", callback_data="icchelp:home"),
    ])
    return InlineKeyboardMarkup(rows)


def start_keyboard(chat_id, bot_username=None):
    rows = [
        [styled_button("📦 REPOSITORY", callback_data="gmrepo:show", style="success")],
        [styled_button("📚 HELP & COMMANDS", callback_data="icchelp:home", style="primary")],
        [styled_button("🔐 REQUIRED PERMISSIONS", callback_data="iccperm:show", style="success")],
        [styled_button("📌 HOW TO PROMOTE ME", callback_data="iccpromote:show", style="primary")],
        [styled_button("👑 GOVIND BOTS ICC OWNER", callback_data="iccowner:show", style="success")],
    ]
    username = (bot_username or BOT_USERNAME or "").lstrip("@")
    if username:
        rows.append([styled_button("➕ ADD TO YOUR GROUP", url=f"https://t.me/{username}?startgroup=true", style="success")])
    return InlineKeyboardMarkup(rows)


def callback_only_keyboard(markup):
    """Keep working callback buttons if Telegram rejects an external URL button."""
    if not markup:
        return None
    rows = []
    for row in markup.inline_keyboard:
        safe_row = [button for button in row if button.callback_data]
        if safe_row:
            rows.append(safe_row)
    return InlineKeyboardMarkup(rows) if rows else None


async def reply_with_safe_buttons(message, text, chat_id=None, image_name=None, markup_override=None, parse_mode=None):
    """Send a branded image panel; gracefully fall back if image/buttons are unavailable."""
    text = stylize_text(text)
    markup = markup_override if markup_override is not None else buttons(chat_id)
    safe_markup = callback_only_keyboard(markup)
    image_path = Path("assets") / image_name if image_name else None
    media_field = "start" if image_name == "start_image.jpg.png" else "help" if image_name == "help_image.jpg.png" else None
    custom_media = get_media(media_field) if media_field else None

    if custom_media:
        try:
            if custom_media.get("type") == "video":
                return await message.reply_video(video=custom_media["file_id"], caption=text, parse_mode=parse_mode, reply_markup=markup)
            return await message.reply_photo(photo=custom_media["file_id"], caption=text, parse_mode=parse_mode, reply_markup=markup)
        except (OSError, RPCError):
            pass

    if image_path and image_path.is_file():
        try:
            return await message.reply_photo(
                photo=str(image_path),
                caption=text,
                parse_mode=parse_mode,
                reply_markup=markup,
            )
        except ButtonUrlInvalid:
            return await message.reply_photo(
                photo=str(image_path), caption=text, parse_mode=parse_mode,
                reply_markup=safe_markup,
            )
        except (OSError, RPCError):
            pass

    try:
        return await reply_styled(message, 
            text,
            reply_markup=markup,
            disable_web_page_preview=True,
            parse_mode=parse_mode,
        )
    except ButtonUrlInvalid:
        return await reply_styled(message, text, reply_markup=safe_markup,
            disable_web_page_preview=True, parse_mode=parse_mode)


def buttons(chat_id=None):
    rows = []
    owner_url = _valid_button_url(OWNER_URL)
    add_url = (
        _valid_button_url(f"https://t.me/{BOT_USERNAME}?startgroup=true")
        if BOT_USERNAME else None
    )
    group_url = _valid_button_url(GROUP_URL)
    channel_url = _valid_button_url(CHANNEL_URL)

    first_row = []
    if owner_url:
        first_row.append(styled_button("👤 Owner", url=owner_url))
    if add_url:
        first_row.append(styled_button("➕ Add Me To Your Group", url=add_url))
    if first_row:
        rows.append(first_row)

    second_row = []
    if group_url:
        second_row.append(styled_button("📢 Group / Channel", url=group_url))
    if channel_url:
        second_row.append(styled_button("📡 Updates Channel", url=channel_url))
    if second_row:
        rows.append(second_row)

    if chat_id and chat_id < 0:
        rows.insert(0, [styled_button("⚙️ Group Settings", callback_data=f"gm:home:{chat_id}")])

    # Telegram rejects an empty inline keyboard; return None when no links are configured.
    return InlineKeyboardMarkup(rows) if rows else None


_COMMAND_ADMIN_CACHE = {}
_COMMAND_ADMIN_CACHE_TTL = 5.0


async def is_admin(message):
    if not message.from_user:
        return False
    key = (message.chat.id, message.from_user.id)
    now = asyncio.get_running_loop().time()
    cached = _COMMAND_ADMIN_CACHE.get(key)
    if cached and cached[0] > now:
        return cached[1]
    try:
        member = await app.get_chat_member(*key)
        result = member.status in (
            ChatMemberStatus.OWNER,
            ChatMemberStatus.ADMINISTRATOR
        )
    except RPCError:
        result = False
    if len(_COMMAND_ADMIN_CACHE) > 10000:
        _COMMAND_ADMIN_CACHE.clear()
    _COMMAND_ADMIN_CACHE[key] = (now + _COMMAND_ADMIN_CACHE_TTL, result)
    return result


async def command_allowed(message):
    if message.chat.type.value not in ("group", "supergroup"):
        await reply_styled(message, "⚠️ Ye command group mein use karein.")
        return False

    if not await is_admin(message):
        await reply_styled(message, 
            "❌ Sirf group admins ye command use kar sakte hain."
        )
        return False

    return True


async def get_target(message):
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user

    args = (message.text or "").split()
    if len(args) < 2:
        return None

    value = args[1]

    try:
        if value.startswith("@"):
            return await app.get_users(value)

        if re.fullmatch(r"-?\d+", value):
            return await app.get_users(int(value))
    except RPCError:
        return None

    return None


async def reason_from_message(message):
    args = (message.text or "").split(maxsplit=2)

    if message.reply_to_message:
        return args[1] if len(args) > 1 else "No reason provided"

    return args[2] if len(args) > 2 else "No reason provided"


async def mute_user(chat_id, user_id):
    await app.restrict_chat_member(
        chat_id,
        user_id,
        ChatPermissions(
            can_send_messages=False,
            can_send_audios=False,
            can_send_documents=False,
            can_send_photos=False,
            can_send_videos=False,
            can_send_video_notes=False,
            can_send_voice_notes=False,
            can_send_polls=False,
            can_send_other_messages=False,
            can_add_web_page_previews=False
        )
    )


async def unmute_user(chat_id, user_id):
    await app.restrict_chat_member(
        chat_id,
        user_id,
        ChatPermissions(
            can_send_messages=True,
            can_send_audios=True,
            can_send_documents=True,
            can_send_photos=True,
            can_send_videos=True,
            can_send_video_notes=True,
            can_send_voice_notes=True,
            can_send_polls=True,
            can_send_other_messages=True,
            can_add_web_page_previews=True
        )
    )


@app.on_message(filters.command("start"))
async def start_handler(_, message):
    name = message.from_user.first_name if message.from_user else "there"
    text = (
        f"👋 <a href=\"tg://user?id={message.from_user.id}\">{name}</a>!\n\n"
        "🍃 ˹TEAM ICC MANAGER BOT˼\n"
        "Your all-in-one group management assistant.\nAdd me to your group, promote me as admin, and manage your community with interactive controls.\n\n"
        "Commands: <code>/ban</code>, <code>/unban</code>, <code>/mute</code>, <code>/unmute</code>, "
        "<code>/gban</code>, <code>/ungban</code>, <code>/gmute</code>, <code>/ungmute</code>"
    )
    me = await _get_bot_me()
    await reply_with_safe_buttons(message, text, message.chat.id, "start_image.jpg.png", start_keyboard(message.chat.id, me.username), ParseMode.HTML)


@app.on_message(filters.command(["help", "commands"]))
async def help_handler(_, message):
    await reply_with_safe_buttons(
        message,
        f"{message.from_user.mention if message.from_user else ''}\n\n{HELP_HEADER}",
        image_name="help_image.jpg.png",
        markup_override=help_main_keyboard(),
    )


async def edit_panel(query, *, caption, parse_mode=None, reply_markup=None):
    """Edit photo captions or ordinary text messages with the same callback UI."""
    caption = stylize_text(caption)
    if query.message.photo or query.message.video or query.message.document or query.message.animation:
        return await query.message.edit_caption(
            caption=caption, parse_mode=parse_mode, reply_markup=reply_markup
        )
    return await query.message.edit_text(
        text=caption, parse_mode=parse_mode, reply_markup=reply_markup
    )


@app.on_callback_query(filters.regex(r"^gmrepo:show$"))
async def repository_panel_callback(_, query):
    repo_url = get_repo_url()
    if not repo_url:
        return await query.answer("Repository link has not been configured yet.", show_alert=True)
    media = get_media("repo")
    markup = InlineKeyboardMarkup([
        [styled_button("📦 OPEN REPOSITORY", url=repo_url, style="success")],
        [styled_button("🏠 HOME", callback_data="iccstart:home")],
    ])
    caption = "📦 <b>TEAM ICC MANAGER BOT REPOSITORY</b>\\nOpen the public repository using the button below."
    try:
        if media and media.get("type") == "video":
            await query.message.reply_video(media["file_id"], caption=caption, parse_mode=ParseMode.HTML, reply_markup=markup)
        elif media:
            await query.message.reply_photo(media["file_id"], caption=caption, parse_mode=ParseMode.HTML, reply_markup=markup)
        else:
            await query.message.reply_text(caption, parse_mode=ParseMode.HTML, reply_markup=markup)
        await query.answer()
    except RPCError:
        await query.answer("Could not send repository panel media.", show_alert=True)


@app.on_callback_query(filters.regex(r"^icchelp:"))
async def help_callback(_, query):
    parts = query.data.split(":")
    action = parts[1]
    if action == "home":
        await edit_panel(query,
            caption=stylize_text(HELP_HEADER),
            reply_markup=help_main_keyboard(),
        )
    elif action == "cat":
        category = parts[2]
        if category not in HELP_CATEGORIES:
            return await query.answer("Unknown category.", show_alert=True)
        title, entries = HELP_CATEGORIES[category]
        rows = [
            [styled_button(label, callback_data=f"icchelp:cmd:{category}:{i}")]
            for i, (label, _) in enumerate(entries)
        ]
        rows.append([styled_button("⬅️ BACK TO CATEGORIES", callback_data="icchelp:home")])
        await edit_panel(query,
            caption=stylize_text(f"<b>{title}</b>\n\nSelect a command for full help."),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(rows),
        )
    elif action == "cmd":
        category, index = parts[2], int(parts[3])
        entries = HELP_CATEGORIES.get(category, (None, []))[1]
        if index < 0 or index >= len(entries):
            return await query.answer("Command not found.", show_alert=True)
        label, description = entries[index]
        await edit_panel(query,
            caption=stylize_text(f"<b>{label}</b>\n\n{description}"),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [styled_button("⬅️ BACK TO COMMANDS", callback_data=f"icchelp:cat:{category}")],
                [styled_button("🏠 HELP CATEGORIES", callback_data="icchelp:home")],
            ]),
        )
    await query.answer()


@app.on_callback_query(filters.regex(r"^iccpromote:"))
async def promote_guide_callback(_, query):
    text = (
        "<b>📌 HOW TO PROMOTE TEAM ICC MANAGER BOT</b>\n\n"
        "1. Open your Telegram group.\n"
        "2. Tap the group name → Edit → Administrators.\n"
        "3. Choose Add Administrator and select this bot.\n"
        "4. Enable the permissions shown in the Required Permissions panel.\n"
        "5. Save changes, then send /settings in the group.\n\n"
        "Only the group owner or an admin allowed to add administrators can promote the bot."
    )
    await edit_panel(query,caption=text, parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([
            [styled_button("🔐 REQUIRED PERMISSIONS", callback_data="iccperm:show", style="success")],
            [styled_button("⚙️ SETTINGS GUIDE", callback_data="icchelp:guide", style="primary")],
            [styled_button("⬅️ BACK TO START", callback_data="iccstart:home", style="primary")],
        ]))
    await query.answer()


@app.on_callback_query(filters.regex(r"^iccowner:"))
async def owner_panel_callback(_, query):
    text = (
        "<b>👑 GOVIND BOTS ICC OWNER</b>\n\n"
        "Team ICC Manager Bot\n"
        "Powered by GOVIND BOTS.\n\n"
        f"Owner ID: <code>{OWNER_ID}</code>"
    )
    await edit_panel(query,caption=text, parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([
            [styled_button("⬅️ BACK TO START", callback_data="iccstart:home", style="primary")]
        ]))
    await query.answer()


@app.on_callback_query(filters.regex(r"^iccstart:home$"))
async def start_home_callback(_, query):
    await edit_panel(query,
        caption=stylize_text("🍃 TEAM ICC MANAGER BOT\nYour all-in-one group management assistant."),
        reply_markup=start_keyboard(query.message.chat.id, (await _get_bot_me()).username),
    )
    await query.answer()


@app.on_callback_query(filters.regex(r"^icchelp:guide$"))
async def help_guide_callback(_, query):
    text = (
        "<b>⚙️ GROUP SETTINGS — QUICK GUIDE</b>\n\n"
        "1. Add this bot to your group.\n"
        "2. Promote it as administrator and grant the required permissions.\n"
        "3. Send /settings in the group.\n"
        "4. Choose a category, then tap a setting to switch it ON or OFF.\n"
        "5. Test each protection with a non-admin account.\n\n"
        "Settings are saved separately for each group."
    )
    await edit_panel(query,caption=text, parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([
            [styled_button("🔐 REQUIRED PERMISSIONS", callback_data="iccperm:show", style="success")],
            [styled_button("⬅️ BACK TO START", callback_data="iccstart:home", style="primary")],
        ]))
    await query.answer()


@app.on_callback_query(filters.regex(r"^iccperm:"))
async def permission_callback(_, query):
    text = (
        "<b>🤖 BOT ADMIN PERMISSIONS</b>\n\n"
        "Promote Team ICC Manager Bot to administrator and enable:\n"
        "• Delete Messages — anti-spam and cleanup\n"
        "• Ban Users — ban, unban and bio-link enforcement\n"
        "• Restrict Members — mute and anti-flood\n"
        "• Invite Users — optional, only if you use invite management\n\n"
        "For link/anti-spam scanning, disable Group Privacy via @BotFather."
    )
    await edit_panel(query,
        caption=stylize_text(text), parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([
            [styled_button("📌 HOW TO PROMOTE ME", callback_data="iccpromote:show", style="primary")],
            [styled_button("⬅️ BACK TO START", callback_data="iccstart:home", style="success")],
        ]),
    )
    await query.answer()




def _load_warn_data():
    try:
        value = json.loads(WARN_DATA_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


WARN_DATA = load_state("warning_data", _load_warn_data())


def _save_warn_data():
    temp = WARN_DATA_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(WARN_DATA, indent=2), encoding="utf-8")
    temp.replace(WARN_DATA_FILE)
    save_state("warning_data", WARN_DATA)


def _warn_settings(chat_id):
    group = WARN_DATA.setdefault(str(chat_id), {"limit": 3, "duration": 604800, "users": {}})
    group.setdefault("limit", 3)
    group.setdefault("duration", 604800)
    group.setdefault("users", {})
    return group


def _active_warns(group, user_id):
    now = datetime.now(timezone.utc).timestamp()
    cutoff = now - int(group["duration"])
    values = [float(x) for x in group["users"].get(str(user_id), []) if float(x) >= cutoff]
    group["users"][str(user_id)] = values
    return values


def _parse_duration(value):
    match = re.fullmatch(r"([1-9]\d*)([smhdw])", value.lower())
    if not match:
        return None
    amount = int(match.group(1))
    scale = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[match.group(2)]
    seconds = amount * scale
    return seconds if 60 <= seconds <= 31536000 else None



# ==================== INTERACTIVE PROMOTION ====================
# Keep the pending panel in memory only; every callback re-checks Telegram rights.
PROMOTE_RIGHTS = [
    ("can_manage_chat", "Manage Chat"),
    ("can_change_info", "Change Group Info"),
    ("can_delete_messages", "Delete Messages"),
    ("can_restrict_members", "Ban Users"),
    ("can_invite_users", "Invite Users"),
    ("can_pin_messages", "Pin Messages"),
    ("can_promote_members", "Add New Admins"),
    ("can_manage_video_chats", "Manage Video Chats"),
    ("can_manage_topics", "Manage Topics"),
    ("can_post_messages", "Post Messages"),
    ("can_edit_messages", "Edit Messages"),
    ("can_post_stories", "Post Stories"),
    ("can_edit_stories", "Edit Stories"),
    ("can_delete_stories", "Delete Stories"),
    ("can_manage_direct_messages", "Manage Direct Messages"),
    ("can_manage_ranks", "Manage Member Ranks"),
    ("can_manage_linked_peers", "Manage Linked Communities"),
    ("is_anonymous", "Anonymous Admin"),
]
try:
    _CHAT_PRIVILEGE_FIELDS = set(inspect.signature(ChatPrivileges).parameters)
except (TypeError, ValueError):
    _CHAT_PRIVILEGE_FIELDS = set()

# Only expose rights supported by the installed PyrogramMod ChatPrivileges model.
PROMOTE_RIGHTS = [
    (field, label) for field, label in PROMOTE_RIGHTS
    if field in _CHAT_PRIVILEGE_FIELDS
]
_PENDING_PROMOTIONS = {}
_PROMOTION_TTL = 600


def _member_right(member, field):
    """Read an administrator right across Pyrogram/PyrogramMod model layouts."""
    direct = getattr(member, field, None)
    privileges = getattr(member, "privileges", None)
    nested = getattr(privileges, field, None)
    # Some forks expose a direct property while others expose privileges.
    # Treat either explicit True as granted; do not let a stale/empty direct
    # property mask the nested ChatPrivileges value.
    if direct is True or nested is True:
        return True
    if direct is False or nested is False:
        return False
    return None


def _member_can_promote(member):
    if member.status == ChatMemberStatus.OWNER:
        return True
    if member.status != ChatMemberStatus.ADMINISTRATOR:
        return False
    return _member_right(member, "can_promote_members") is True


async def _promotion_access(chat_id, user_id):
    """Return a human-readable error if either the requester or bot lacks rights."""
    try:
        requester = await app.get_chat_member(chat_id, user_id)
    except RPCError:
        return "Unable to verify your administrator permissions. Please try again."
    if not _member_can_promote(requester):
        return "You need the Add New Admins permission to use /promote."

    try:
        bot_user = await _get_bot_me()
        bot_member = await app.get_chat_member(chat_id, bot_user.id)
    except RPCError:
        return "I could not verify my administrator permissions. Please make me an admin."
    if not _member_can_promote(bot_member):
        return "I need the Add New Admins permission. Please update my administrator rights."
    return None


def _promotion_keyboard(token, selected):
    rows = []
    for index, (field, label) in enumerate(PROMOTE_RIGHTS):
        enabled = bool(selected.get(field, False))
        rows.append([
            styled_button(
                f"{'🟢' if enabled else '⚪'} {label}: {'ON' if enabled else 'OFF'}",
                callback_data=f"promote:toggle:{token}:{index}",
                style="success" if enabled else "primary",
            )
        ])
    rows.append([
        styled_button("✅ CONFIRM PROMOTION", callback_data=f"promote:confirm:{token}", style="success"),
        styled_button("✖ CANCEL", callback_data=f"promote:cancel:{token}", style="danger"),
    ])
    return InlineKeyboardMarkup(rows)


def _promotion_panel_text(user, selected):
    enabled_count = sum(bool(value) for value in selected.values())
    return (
        "<b>👑 ADMIN PROMOTION PANEL</b>\n\n"
        f"<b>Target:</b> {user.mention}\n"
        f"<b>User ID:</b> <code>{user.id}</code>\n\n"
        "Tap each permission to switch it ON or OFF.\n"
        "Only the selected permissions will be granted after confirmation.\n\n"
        f"<b>Selected permissions:</b> {enabled_count}/{len(PROMOTE_RIGHTS)}"
    )


@app.on_message(filters.command(["promote", "admin"]) & filters.group)
async def promote_command(_, message):
    if not message.from_user:
        return await reply_styled(message, "Unable to identify the command sender.")

    # Reply form: /promote [custom title]
    # Username form: /promote @username [custom title]
    args = (message.text or "").split(maxsplit=1)
    argument_text = args[1].strip() if len(args) > 1 else ""
    title = ""
    target = None

    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        title = argument_text
    elif argument_text:
        pieces = argument_text.split(maxsplit=1)
        username = pieces[0].strip()
        title = pieces[1].strip() if len(pieces) > 1 else ""
        if not username.startswith("@"):
            return await reply_styled(message, "Use /promote @username [custom title], or reply to a member with /promote [custom title].")
        try:
            target = await app.get_users(username)
        except RPCError:
            return await reply_styled(message, "I could not find that Telegram username.")
    else:
        return await reply_styled(message, "Reply to a member with /promote [title], or use /promote @username [title].")

    if title and (len(title) > 16 or any(ord(char) > 0xFFFF for char in title)):
        return await reply_styled(message, "The custom administrator title must be 0–16 characters and cannot contain emoji.")

    access_error = await _promotion_access(message.chat.id, message.from_user.id)
    if access_error:
        return await reply_styled(message, f"❌ {access_error}")
    bot_user = await _get_bot_me()
    if target.is_bot or target.id == bot_user.id:
        return await reply_styled(message, "Bot accounts cannot be promoted with this panel.")
    if target.id == message.from_user.id:
        return await reply_styled(message, "You cannot promote yourself.")

    try:
        target_member = await app.get_chat_member(message.chat.id, target.id)
    except RPCError:
        return await reply_styled(message, "Unable to find that member in this group.")
    if target_member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
        return await reply_styled(message, "That member is already an administrator or the group owner.")

    if not PROMOTE_RIGHTS:
        return await reply_styled(message, "This installation does not support Telegram admin-rights controls. Please update PyrogramMod.")

    token = secrets.token_urlsafe(5).replace("-", "").replace("_", "")[:8]
    # Start with practical group-admin rights selected. The caller can
    # still turn any right off before confirming. "Add New Admins" is
    # intentionally opt-in so a promoted member cannot promote others by default.
    default_rights = {
        "can_manage_chat",
        "can_change_info",
        "can_delete_messages",
        "can_restrict_members",
        "can_invite_users",
        "can_pin_messages",
        "can_manage_video_chats",
        "can_manage_topics",
    }
    selected = {
        field: field in default_rights
        for field, _ in PROMOTE_RIGHTS
    }
    _PENDING_PROMOTIONS[token] = {
        "chat_id": message.chat.id,
        "target_id": target.id,
        "requester_id": message.from_user.id,
        "selected": selected,
        "title": title,
        "created_at": datetime.now(timezone.utc).timestamp(),
    }
    await reply_styled(
        message,
        _promotion_panel_text(target, selected),
        parse_mode=ParseMode.HTML,
        reply_markup=_promotion_keyboard(token, selected),
    )


@app.on_callback_query(filters.regex(r"^promote:"))
async def promote_callback(_, query):
    parts = query.data.split(":")
    action = parts[1]
    token = parts[2]
    pending = _PENDING_PROMOTIONS.get(token)

    if not pending:
        return await query.answer("This promotion panel has expired. Run /promote again.", show_alert=True)
    if query.message.chat.id != pending["chat_id"]:
        return await query.answer("This panel belongs to another group.", show_alert=True)
    if not query.from_user or query.from_user.id != pending["requester_id"]:
        return await query.answer("Only the admin who opened this panel can use it.", show_alert=True)
    if datetime.now(timezone.utc).timestamp() - pending["created_at"] > _PROMOTION_TTL:
        _PENDING_PROMOTIONS.pop(token, None)
        return await query.answer("This panel has expired. Run /promote again.", show_alert=True)

    access_error = await _promotion_access(pending["chat_id"], query.from_user.id)
    if access_error:
        _PENDING_PROMOTIONS.pop(token, None)
        return await query.answer(access_error, show_alert=True)

    if action == "toggle":
        try:
            index = int(parts[3])
            field, _ = PROMOTE_RIGHTS[index]
        except (IndexError, ValueError):
            return await query.answer("Invalid permission selection.", show_alert=True)
        pending["selected"][field] = not pending["selected"].get(field, False)
        try:
            target = await app.get_users(pending["target_id"])
            await query.message.edit_text(
                stylize_text(_promotion_panel_text(target, pending["selected"])),
                parse_mode=ParseMode.HTML,
                reply_markup=_promotion_keyboard(token, pending["selected"]),
            )
        except RPCError:
            return await query.answer("Unable to refresh this panel. Please run /promote again.", show_alert=True)
        return await query.answer(f"{dict(PROMOTE_RIGHTS)[field]}: {'ON' if pending['selected'][field] else 'OFF'}")

    if action == "cancel":
        _PENDING_PROMOTIONS.pop(token, None)
        await query.message.edit_text(stylize_text("Promotion cancelled. No administrator rights were changed."))
        return await query.answer("Cancelled.")

    if action == "confirm":
        if not any(pending["selected"].values()):
            return await query.answer("Select at least one permission before confirming.", show_alert=True)
        # Verify the target is still a regular group member and the requester/bot still have rights.
        try:
            target_member = await app.get_chat_member(pending["chat_id"], pending["target_id"])
        except RPCError:
            return await query.answer("The target is no longer available in this group.", show_alert=True)
        if target_member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
            _PENDING_PROMOTIONS.pop(token, None)
            return await query.answer("The target is already an administrator.", show_alert=True)

        # Telegram only lets an administrator grant rights that the bot
        # itself is allowed to delegate. Check the bot's live rights before
        # sending channels.EditAdmin, so the panel cannot request impossible
        # permissions and return an opaque RIGHT_FORBIDDEN error.
        try:
            bot_user = await _get_bot_me()
            bot_member = await app.get_chat_member(pending["chat_id"], bot_user.id)
        except RPCError as error:
            return await query.answer(
                f"Cannot verify bot admin rights ({error.__class__.__name__}).",
                show_alert=True,
            )

        if bot_member.status != ChatMemberStatus.OWNER:
            missing_rights = []
            for field, label in PROMOTE_RIGHTS:
                if not pending["selected"].get(field):
                    continue
                # is_anonymous is an admin identity setting, not a delegated
                # moderation capability; Telegram handles it separately.
                if field == "is_anonymous":
                    continue
                actual = _member_right(bot_member, field)
                if actual is False:
                    missing_rights.append(label)
            if missing_rights:
                # Telegram callback alerts have a strict short-text limit.
                # Keep the alert compact to avoid MESSAGE_TOO_LONG.
                alert_text = "Bot lacks: " + ", ".join(missing_rights[:4])
                if len(missing_rights) > 4:
                    alert_text += f" (+{len(missing_rights) - 4} more)"
                alert_text = alert_text[:180]
                return await query.answer(alert_text, show_alert=True)

        try:
            privileges = ChatPrivileges(**pending["selected"])
        except (TypeError, ValueError) as error:
            return await query.answer(
                f"Invalid admin-rights selection: {error.__class__.__name__}.",
                show_alert=True,
            )
        try:
            await app.promote_chat_member(
                pending["chat_id"],
                pending["target_id"],
                privileges=privileges,
            )
        except (RPCError, TypeError, ValueError) as error:
            detail = str(error).strip().replace("\n", " ")
            message_text = (
                f"Promotion failed: {error.__class__.__name__}"
                + (f" — {detail}" if detail else "")
            )
            return await query.answer(message_text[:190], show_alert=True)

        title_note = ""
        if pending.get("title"):
            try:
                await app.set_administrator_title(
                    pending["chat_id"], pending["target_id"], pending["title"]
                )
                title_note = f"\nCustom title: <b>{html.escape(pending['title'])}</b>"
            except RPCError as error:
                title_note = (
                    f"\n⚠️ Promotion succeeded, but the title could not be set "
                    f"({error.__class__.__name__}). You can retry with /title by reply."
                )

        _PENDING_PROMOTIONS.pop(token, None)
        selected_labels = [label for field, label in PROMOTE_RIGHTS if pending["selected"].get(field)]
        result = (
            "<b>✅ MEMBER PROMOTED SUCCESSFULLY</b>\n\n"
            f"User ID: <code>{pending['target_id']}</code>\n"
            f"Granted permissions: {', '.join(selected_labels)}"
            f"{title_note}"
        )
        await query.message.edit_text(stylize_text(result), parse_mode=ParseMode.HTML)
        return await query.answer("Promotion successful.")

    await query.answer("Unknown action.", show_alert=True)

# ================== END INTERACTIVE PROMOTION ==================

# ==================== ADMIN MANAGEMENT COMMANDS ====================
async def _resolve_replied_member(message, command_name):
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await reply_styled(
            message,
            f"Reply to the member's message with {command_name}."
        )
        return None
    return message.reply_to_message.from_user


@app.on_message(filters.command(["demote", "unadmin"]) & filters.group)
async def unadmin_command(_, message):
    if not message.from_user:
        return await reply_styled(message, "Unable to identify the command sender.")

    access_error = await _promotion_access(message.chat.id, message.from_user.id)
    if access_error:
        return await reply_styled(message, f"❌ {access_error}")

    target = None
    args = (message.text or "").split(maxsplit=1)
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
    elif len(args) > 1 and args[1].strip().startswith("@"):
        try:
            target = await app.get_users(args[1].strip().split()[0])
        except RPCError:
            return await reply_styled(message, "I could not find that Telegram username.")
    else:
        return await reply_styled(message, "Reply to an administrator with /demote, or use /demote @username.")
    bot_user = await _get_bot_me()
    if target.id == bot_user.id:
        return await reply_styled(message, "I cannot remove my own administrator status with this command.")
    if target.id == message.from_user.id:
        return await reply_styled(message, "You cannot remove your own administrator status.")

    try:
        member = await app.get_chat_member(message.chat.id, target.id)
    except RPCError:
        return await reply_styled(message, "Unable to find that member in this group.")

    if member.status == ChatMemberStatus.OWNER:
        return await reply_styled(message, "The group owner cannot be demoted.")
    if member.status != ChatMemberStatus.ADMINISTRATOR:
        return await reply_styled(message, "That member is not an administrator.")

    try:
        # Telegram demotes when every ChatPrivileges flag is False.
        await app.promote_chat_member(
            message.chat.id,
            target.id,
            privileges=ChatPrivileges(),
        )
    except RPCError as error:
        return await reply_styled(
            message,
            f"Unable to remove administrator rights ({error.__class__.__name__}). "
            "The bot must have sufficient admin rights, and Telegram may prevent it "
            "from editing an administrator with higher or equal authority."
        )

    await reply_styled(
        message,
        f"✅ Administrator rights removed from {target.mention}."
    )


@app.on_message(filters.command("title") & filters.group)
async def admin_title_command(_, message):
    if not message.from_user:
        return await reply_styled(message, "Unable to identify the command sender.")

    access_error = await _promotion_access(message.chat.id, message.from_user.id)
    if access_error:
        return await reply_styled(message, f"❌ {access_error}")

    target = None
    args = (message.text or "").split(maxsplit=1)
    title = ""
    if message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
        title = args[1].strip() if len(args) > 1 else ""
    elif len(args) > 1 and args[1].strip().startswith("@"):
        pieces = args[1].strip().split(maxsplit=1)
        try:
            target = await app.get_users(pieces[0])
        except RPCError:
            return await reply_styled(message, "I could not find that Telegram username.")
        title = pieces[1].strip() if len(pieces) > 1 else ""
    else:
        return await reply_styled(message, "Reply to an administrator with /title [custom title], or use /title @username [custom title].")
    bot_user = await _get_bot_me()
    if target.id == bot_user.id:
        return await reply_styled(message, "I cannot set a custom administrator title for myself.")

    try:
        member = await app.get_chat_member(message.chat.id, target.id)
    except RPCError:
        return await reply_styled(message, "Unable to find that member in this group.")

    if member.status == ChatMemberStatus.OWNER:
        return await reply_styled(message, "A custom administrator title cannot be set for the group owner.")
    if member.status != ChatMemberStatus.ADMINISTRATOR:
        return await reply_styled(message, "That member is not an administrator. Promote them first.")

    if len(title) > 16:
        return await reply_styled(message, "The custom administrator title must be 0–16 characters.")
    if any(ord(char) > 0xFFFF for char in title):
        return await reply_styled(message, "Emoji are not supported in custom administrator titles.")

    try:
        await app.set_administrator_title(message.chat.id, target.id, title)
    except RPCError as error:
        return await reply_styled(
            message,
            f"Unable to update the administrator title ({error.__class__.__name__}). "
            "The bot can edit titles only for administrators it is allowed to manage."
        )

    if title:
        await reply_styled(message, f"✅ Custom administrator title set to <b>{html.escape(title)}</b> for {target.mention}.", parse_mode=ParseMode.HTML)
    else:
        await reply_styled(message, f"✅ Custom administrator title cleared for {target.mention}.")


# ================== END ADMIN MANAGEMENT COMMANDS ==================



@app.on_message(filters.command(["warn", "unwarn", "warns", "setwarnlimit", "setwarnduration"]))
async def warning_handler(_, message):
    if not await command_allowed(message):
        return
    command = message.command[0].lower()
    group = _warn_settings(message.chat.id)

    if command == "setwarnlimit":
        if len(message.command) < 2 or not message.command[1].isdigit():
            return await reply_styled(message, "Usage: /setwarnlimit 3 (choose 1–20)")
        limit = int(message.command[1])
        if not 1 <= limit <= 20:
            return await reply_styled(message, "Warn limit must be between 1 and 20.")
        group["limit"] = limit
        _save_warn_data()
        return await reply_styled(message, f"Warn limit updated: {limit}")

    if command == "setwarnduration":
        duration = _parse_duration(message.command[1]) if len(message.command) > 1 else None
        if not duration:
            return await reply_styled(message, "Usage: /setwarnduration 7d (examples: 30m, 12h, 7d, 2w)")
        group["duration"] = duration
        _save_warn_data()
        return await reply_styled(message, f"Warn expiry duration updated to {message.command[1]}.")

    target = await get_target(message)
    if not target:
        return await reply_styled(message, "Reply to a user's message or use /warn @username.")
    if target.is_bot or (message.from_user and target.id == message.from_user.id):
        return await reply_styled(message, "That user cannot be warned.")

    values = _active_warns(group, target.id)
    if command == "warns":
        _save_warn_data()
        return await reply_styled(message, f"{target.mention}: {len(values)}/{group['limit']} active warnings.")

    if command == "unwarn":
        if values:
            values.pop()
        group["users"][str(target.id)] = values
        _save_warn_data()
        return await reply_styled(message, f"Removed one warning from {target.mention}. Current: {len(values)}/{group['limit']}.")

    values.append(datetime.now(timezone.utc).timestamp())
    group["users"][str(target.id)] = values
    _save_warn_data()
    if len(values) >= int(group["limit"]):
        try:
            await app.ban_chat_member(message.chat.id, target.id)
            group["users"].pop(str(target.id), None)
            _save_warn_data()
            return await reply_styled(message, f"🚫 {target.mention} reached the warning limit ({group['limit']}) and was banned.")
        except RPCError as error:
            return await reply_styled(message, f"Could not apply the warn-limit action: {error.__class__.__name__}. Check the bot's Ban Users permission.")
    await reply_styled(message, f"⚠️ {target.mention} warned: {len(values)}/{group['limit']}. Warnings expire after {int(group['duration']) // 86400} day(s).")



@app.on_message(filters.command("owner"))
async def owner_handler(_, message):
    owner_name = os.getenv("OWNER_NAME", "GOVIND BOTS")
    owner_url = _valid_button_url(OWNER_URL)
    owner_line = f'<a href="{owner_url}">{owner_name}</a>' if owner_url else owner_name
    text = (
        "👑 <b>TEAM ICC | GOVIND BOTS ICC OWNER</b>\n\n"
        f"👤 <b>Owner:</b> {owner_line}\n"
        f"🆔 <b>Owner ID:</b> <code>{OWNER_ID}</code>\n"
        "💙 <b>Powered by GOVIND BOTS</b>"
    )
    image_path = Path("assets") / "owner_image.jpg.png"
    if image_path.is_file():
        try:
            await message.reply_photo(str(image_path), caption=stylize_text(text), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[styled_button("👤 OWNER PROFILE", url=owner_url)]]) if owner_url else None)
            return
        except (OSError, RPCError):
            pass
    await reply_styled(message, text, parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup([[styled_button("👤 OWNER PROFILE", url=owner_url)]]) if owner_url else None, disable_web_page_preview=True)


@app.on_message(filters.command([
    "ban", "unban", "mute", "unmute",
    "gban", "ungban", "gmute", "ungmute"
]))
async def moderation_handler(_, message):
    command = message.command[0].lower()

    if not await command_allowed(message):
        return

    target = await get_target(message)

    if not target:
        await reply_styled(message, 
            "⚠️ User ke message par reply karein ya @username dein.\n"
            "Example: `/ban @username spam`"
        )
        return

    if target.is_bot:
        await reply_styled(message, "❌ Bot accounts ko moderate nahi kar sakte.")
        return

    if message.from_user and target.id == message.from_user.id:
        await reply_styled(message, "❌ Aap khud par ye action nahi kar sakte.")
        return

    reason = await reason_from_message(message)

    try:
        if command == "ban":
            await app.ban_chat_member(message.chat.id, target.id)
            result = f"🔨 {target.mention} ko group se ban kar diya."

        elif command == "unban":
            await app.unban_chat_member(
                message.chat.id, target.id, only_if_banned=True
            )
            result = f"✅ {target.mention} ka group ban remove kar diya."

        elif command == "mute":
            await mute_user(message.chat.id, target.id)
            result = f"🔇 {target.mention} ko mute kar diya."

        elif command == "unmute":
            await unmute_user(message.chat.id, target.id)
            result = f"🔊 {target.mention} ka mute remove kar diya."

        elif command == "gban":
            DATA["global_bans"].add(str(target.id))
            save_data()
            await app.ban_chat_member(message.chat.id, target.id)
            result = f"🌍 {target.mention} global ban list mein add hua."

        elif command == "ungban":
            DATA["global_bans"].discard(str(target.id))
            save_data()
            result = (
                f"✅ {target.mention} global ban list se remove hua. "
                "Existing group ban ke liye /unban chalayein."
            )

        elif command == "gmute":
            DATA["global_mutes"].add(str(target.id))
            save_data()
            await mute_user(message.chat.id, target.id)
            result = f"🌍🔇 {target.mention} global mute."

        else:
            DATA["global_mutes"].discard(str(target.id))
            save_data()
            result = (
                f"🔊 {target.mention} global mute list se remove hua. "
                "Current group mein /unmute bhi chalayein."
            )

        await reply_styled(message, 
            f"{result}\n\n📝 Reason: {reason}"
        )

    except (ChatAdminRequired, UserAdminInvalid):
        await reply_styled(message, 
            "❌ Bot ko admin banayein aur Ban Users / Restrict Members "
            "permissions dein."
        )
    except RPCError as error:
        await reply_styled(message, 
            f"❌ Telegram error: {error.__class__.__name__}"
        )


@app.on_message(filters.group & ~filters.service, group=1)
async def enforce_global_lists(_, message):
    if not message.from_user:
        return

    user_id = str(message.from_user.id)

    try:
        if user_id in DATA["global_bans"]:
            await app.ban_chat_member(
                message.chat.id, message.from_user.id
            )
            return

        if user_id in DATA["global_mutes"]:
            await message.delete()

    except RPCError:
        pass


@app.on_message(filters.new_chat_members, group=2)
async def check_new_members(_, message):
    for user in message.new_chat_members:
        try:
            if str(user.id) in DATA["global_bans"]:
                await app.ban_chat_member(message.chat.id, user.id)
        except RPCError:
            pass



@app.on_message(filters.new_chat_members, group=3)
async def bot_added_setup_guide(_, message):
    me = await _get_bot_me()
    if not any(member.id == me.id for member in message.new_chat_members):
        return
    text = (
        "<b>👋 THANK YOU FOR ADDING TEAM ICC MANAGER BOT!</b>\n\n"
        "To activate group management, promote me as an administrator.\n\n"
        "<b>Required permissions:</b>\n"
        "• Delete Messages — spam, links and cleanup\n"
        "• Ban Users — ban/unban and member protection\n"
        "• Restrict Members — mute and anti-flood\n"
        "• Invite Users — only if you need invite-management features\n\n"
        "<b>After promotion:</b> send /settings and open each category to configure your group.\n"
        "Use /help for the command guide. Settings are saved per group."
    )
    try:
        await message.reply_text(stylize_text(text), parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [styled_button("🔐 REQUIRED PERMISSIONS", callback_data="iccperm:show", style="success")],
                [styled_button("⚙️ HOW TO USE SETTINGS", callback_data="icchelp:guide", style="primary")],
                [styled_button("📚 COMMAND HELP", callback_data="icchelp:home", style="primary")],
            ]))
    except RPCError:
        pass


@app.on_message(filters.command("id"))
async def id_handler(_, message):
    if message.reply_to_message and message.reply_to_message.from_user:
        await reply_styled(message, 
            f"User ID: `{message.reply_to_message.from_user.id}`\n"
            f"Chat ID: `{message.chat.id}`"
        )
    else:
        user_id = message.from_user.id if message.from_user else "unknown"
        await reply_styled(message, 
            f"Your ID: `{user_id}`\nChat ID: `{message.chat.id}`"
        )


# ==================== HANDLER REGISTRATION ====================
register_bio_link_handlers(app)
register_settings_handlers(app)
register_media_settings_handlers(app, OWNER_ID)
if not IS_CLONE:
    from clone_manager import register_clone_handlers, start_saved_clones, stop_all_clones
    register_clone_handlers(app, API_ID, API_HASH)
else:
    start_saved_clones = stop_all_clones = None
# ===============================================================


async def run_bot():
    await app.start()
    try:
        if not IS_CLONE:
            await start_saved_clones()
        print("Group Manager Bot is running...")
        await idle()
    finally:
        if not IS_CLONE:
            await stop_all_clones()
        await app.stop()


if __name__ == "__main__":
    asyncio.run(run_bot())

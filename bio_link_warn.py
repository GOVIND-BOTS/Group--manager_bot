import re
import os
import json
from pathlib import Path
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardMarkup
from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import RPCError, ChatAdminRequired, UserAdminInvalid, FloodWait
from settings import enabled, set_enabled
from ui import styled_button, reply_styled, stylize_text
from storage import load_state, save_state
import asyncio

# Data files
DATA_DIR = Path(os.getenv("BOT_DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
INSTANCE_ID = re.sub(r"[^A-Za-z0-9_-]", "_", os.getenv("BOT_INSTANCE_ID", "main"))
WARN_DATA_FILE = DATA_DIR / f"bio_warns_{INSTANCE_ID}.json"
NOTIFIED_FILE = DATA_DIR / f"bio_notified_{INSTANCE_ID}.json"   # jis user ko 1 baar already bata diya
WARN_LIMIT = 6

# Telegram group/channel invite / public links
LINK_PATTERN = re.compile(
    r"(?:https?://)?(?:t\.me|telegram\.me|telegram\.dog)/(?:joinchat/|\+|[\w\d_]+)",
    re.IGNORECASE
)

def load_json(file: Path):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}

def save_json(file: Path, data):
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")

WARNS = load_state("bio_warns", load_json(WARN_DATA_FILE))          # {chat_id: {user_id: count}}
NOTIFIED = load_state("bio_notified", load_json(NOTIFIED_FILE))        # {chat_id: [user_id, ...]}

def get_warn_count(chat_id: int, user_id: int) -> int:
    return WARNS.get(str(chat_id), {}).get(str(user_id), 0)

def add_warn(chat_id: int, user_id: int) -> int:
    chat_key = str(chat_id)
    user_key = str(user_id)
    if chat_key not in WARNS:
        WARNS[chat_key] = {}
    WARNS[chat_key][user_key] = WARNS[chat_key].get(user_key, 0) + 1
    save_json(WARN_DATA_FILE, WARNS)
    save_state("bio_warns", WARNS)
    return WARNS[chat_key][user_key]

def reset_warn(chat_id: int, user_id: int):
    chat_key = str(chat_id)
    user_key = str(user_id)
    if chat_key in WARNS and user_key in WARNS[chat_key]:
        del WARNS[chat_key][user_key]
        if not WARNS[chat_key]:
            del WARNS[chat_key]
        save_json(WARN_DATA_FILE, WARNS)
        save_state("bio_warns", WARNS)

def is_already_notified(chat_id: int, user_id: int) -> bool:
    return str(user_id) in NOTIFIED.get(str(chat_id), [])

def mark_notified(chat_id: int, user_id: int):
    chat_key = str(chat_id)
    user_key = str(user_id)
    if chat_key not in NOTIFIED:
        NOTIFIED[chat_key] = []
    if user_key not in NOTIFIED[chat_key]:
        NOTIFIED[chat_key].append(user_key)
        save_json(NOTIFIED_FILE, NOTIFIED)
        save_state("bio_notified", NOTIFIED)

async def is_user_admin(client: Client, chat_id: int, user_id: int) -> bool:
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except RPCError:
        return False

async def has_group_or_channel_link_in_bio(client: Client, user_id: int) -> bool:
    """User ke bio mein Telegram group/channel link hai ya nahi"""
    try:
        user = await client.get_users(user_id)
        bio = getattr(user, "bio", None) or ""
        if not bio:
            try:
                chat = await client.get_chat(user_id)
                bio = getattr(chat, "bio", None) or getattr(chat, "description", None) or ""
            except Exception:
                pass
        if bio and LINK_PATTERN.search(str(bio)):
            return True
    except RPCError:
        pass
    return False


def _bio_panel_keyboard(chat_id: int):
    is_on = enabled(chat_id, "check_links")
    toggle_label = "🟢 LIVE BIO CHECK: ON" if is_on else "🔴 LIVE BIO CHECK: OFF"
    toggle_style = "success" if is_on else "danger"
    return InlineKeyboardMarkup([
        [styled_button(toggle_label, callback_data=f"bio:toggle:{chat_id}", style=toggle_style)],
        [styled_button("🔎 SCAN NOW", callback_data=f"bio:scan:{chat_id}", style="primary")],
        [styled_button("🔄 REFRESH", callback_data=f"bio:panel:{chat_id}", style="primary")],
    ])


def _bio_panel_text(chat_id: int):
    state = "🟢 ON" if enabled(chat_id, "check_links") else "🔴 OFF"
    return (
        "🔎 **BIO LINK SCANNER**\\n\\n"
        f"**Live bio checking:** {state}\\n"
        "When ON, members with Telegram group/channel links in their bio receive warnings as they message.\\n\\n"
        "**Manual scan:** Press SCAN NOW to scan current group members and notify matching members once.\\n"
        "Admins are excluded. The live-check switch does not disable manual scans."
    )


async def _run_bio_scan(client: Client, chat_id: int, status_msg):
    notified_count = 0
    checked = 0
    try:
        async for member in client.get_chat_members(chat_id):
            user = member.user
            if not user or user.is_bot:
                continue
            if member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
                continue
            checked += 1
            if is_already_notified(chat_id, user.id):
                continue
            if await has_group_or_channel_link_in_bio(client, user.id):
                try:
                    await client.send_message(
                        chat_id,
                        stylize_text(
                            f"⚠️ {user.mention}\\n\\n"
                            "Aapke **bio** mein Telegram group/channel ka link hai.\\n"
                            "Kripya bio se link hata den, warna aage warning / ban ho sakta hai."
                        )
                    )
                    mark_notified(chat_id, user.id)
                    notified_count += 1
                    await asyncio.sleep(1.5)
                except FloodWait as e:
                    await asyncio.sleep(e.value + 1)
                except RPCError:
                    pass
            if checked % 50 == 0:
                await asyncio.sleep(1)
    except Exception as e:
        await status_msg.edit_text(
            stylize_text(f"❌ Scan mein error aaya: {e}"),
            reply_markup=_bio_panel_keyboard(chat_id),
        )
        return
    await status_msg.edit_text(
        stylize_text(
            f"✅ Scan complete!\\n\\n"
            f"• Checked: {checked} members\\n"
            f"• Bio mein link wale (1st time notify): {notified_count}"
        ),
        reply_markup=_bio_panel_keyboard(chat_id),
    )


def register_bio_link_handlers(app: Client):
    """
    bot.py mein yeh call karo:
        from bio_link_warn import register_bio_link_handlers
        register_bio_link_handlers(app)
    """

    # ========== 1. Message aate hi check (pehle wala feature) ==========
    @app.on_message(filters.group & ~filters.service & ~filters.bot, group=5)
    async def check_bio_link_and_warn(client: Client, message: Message):
        if not message.from_user:
            return

        user = message.from_user
        chat_id = message.chat.id
        user_id = user.id

        # Admins skip; the Checks switch controls live bio-link enforcement.
        if await is_user_admin(client, chat_id, user_id) or not enabled(chat_id, "check_links"):
            return

        # Bio mein link hai?
        if not await has_group_or_channel_link_in_bio(client, user_id):
            return

        # Warn increment
        current_warns = add_warn(chat_id, user_id)

        try:
            if current_warns >= WARN_LIMIT:
                await client.ban_chat_member(chat_id, user_id)
                reset_warn(chat_id, user_id)
                await reply_styled(message, 
                    f"🚫 {user.mention} ko **ban** kar diya gaya.\n"
                    f"Kyunki unke bio mein group/channel link tha aur warn limit ({WARN_LIMIT}) cross ho gayi."
                )
            else:
                remaining = WARN_LIMIT - current_warns
                await reply_styled(message, 
                    f"⚠️ {user.mention} **Warning** [{current_warns}/{WARN_LIMIT}]\n\n"
                    f"Aapke bio mein Telegram group/channel ka link hai.\n"
                    f"Please bio se link hata do, warna {remaining} warning ke baad ban ho jaoge."
                )
        except (ChatAdminRequired, UserAdminInvalid):
            await reply_styled(message, 
                "❌ Bot ko admin banao aur **Ban Users** permission do."
            )
        except RPCError:
            pass

    # ========== 2. Bio scanner control panel and manual scan ==========
    @app.on_message(filters.command("scanbio") & filters.group)
    async def scan_bio_command(client: Client, message: Message):
        if not message.from_user or not await is_user_admin(client, message.chat.id, message.from_user.id):
            await reply_styled(message, "❌ Sirf group admins use kar sakte hain.")
            return
        await reply_styled(
            message,
            stylize_text(_bio_panel_text(message.chat.id)),
            reply_markup=_bio_panel_keyboard(message.chat.id),
        )

    @app.on_callback_query(filters.regex(r"^bio:(toggle|scan|panel):-?\\d+$"))
    async def bio_panel_callback(client: Client, query):
        parts = query.data.split(":")
        action = parts[1]
        chat_id = int(parts[2])
        if not query.message or query.message.chat.id != chat_id:
            return await query.answer("This panel belongs to another group.", show_alert=True)
        if not query.from_user or not await is_user_admin(client, chat_id, query.from_user.id):
            return await query.answer("Only group admins can control Bio Scanner.", show_alert=True)

        if action == "toggle":
            set_enabled(chat_id, "check_links", not enabled(chat_id, "check_links"))
            await query.message.edit_text(
                stylize_text(_bio_panel_text(chat_id)),
                reply_markup=_bio_panel_keyboard(chat_id),
            )
            return await query.answer(
                "Live bio checking is now " + ("ON." if enabled(chat_id, "check_links") else "OFF.")
            )
        if action == "panel":
            await query.message.edit_text(
                stylize_text(_bio_panel_text(chat_id)),
                reply_markup=_bio_panel_keyboard(chat_id),
            )
            return await query.answer("Status refreshed.")
        if action == "scan":
            await query.answer("Member scan started.")
            await query.message.edit_text(
                stylize_text("🔍 Scanning group members... please wait."),
                reply_markup=None,
            )
            await _run_bio_scan(client, chat_id, query.message)

    # ========== 3. Warns reset command ==========
    @app.on_message(filters.command("resetbiowarn") & filters.group)
    async def reset_bio_warn_cmd(client: Client, message: Message):
        if not await is_user_admin(client, message.chat.id, message.from_user.id):
            await reply_styled(message, "❌ Sirf admins use kar sakte hain.")
            return

        if not message.reply_to_message or not message.reply_to_message.from_user:
            await reply_styled(message, "⚠️ Kisi user ke message pe reply karke `/resetbiowarn` bhejo.")
            return

        target = message.reply_to_message.from_user
        reset_warn(message.chat.id, target.id)
        await reply_styled(message, f"✅ {target.mention} ke bio-link warns reset kar diye.")

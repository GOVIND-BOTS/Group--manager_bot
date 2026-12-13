import re
from pyrogram.types import InlineKeyboardButton, KeyboardButtonStyle

_STYLES = {
    "primary": KeyboardButtonStyle(bg_primary=True),
    "success": KeyboardButtonStyle(bg_success=True),
    "danger": KeyboardButtonStyle(bg_danger=True),
}

_FONT = str.maketrans({
    "A":"𝐀","B":"𝐁","C":"𝐂","D":"𝐃","E":"𝐄","F":"𝐅","G":"𝐆","H":"𝐇","I":"𝐈","J":"𝐉","K":"𝐊","L":"𝐋","M":"𝐌","N":"𝐍","O":"𝐎","P":"𝐏","Q":"𝐐","R":"𝐑","S":"𝐒","T":"𝐓","U":"𝐔","V":"𝐕","W":"𝐖","X":"𝐗","Y":"𝐘","Z":"𝐙",
    "a":"ᴀ","b":"ʙ","c":"ᴄ","d":"ᴅ","e":"ᴇ","f":"ғ","g":"ɢ","h":"ʜ","i":"ɪ","j":"ᴊ","k":"ᴋ","l":"ʟ","m":"ᴍ","n":"ɴ","o":"ᴏ","p":"ᴘ","q":"ǫ","r":"ʀ","s":"s","t":"ᴛ","u":"ᴜ","v":"ᴠ","w":"ᴡ","x":"x","y":"ʏ","z":"ᴢ",
})
_PROTECTED = re.compile(r'(<[^>]+>|\x60[^\x60]*\x60|https?://\S+|t\.me/\S+|/[A-Za-z_]+|@[A-Za-z0-9_]+|\[[^\]]+\]\([^)]+\)|\{[A-Za-z_][A-Za-z0-9_]*\})')

def stylize_text(value):
    if not isinstance(value, str):
        return value
    out, pos = [], 0
    for match in _PROTECTED.finditer(value):
        out.append(value[pos:match.start()].translate(_FONT))
        out.append(match.group(0))
        pos = match.end()
    out.append(value[pos:].translate(_FONT))
    return "".join(out)

def styled_button(text, *args, style=None, **kwargs):
    label = str(text).lower()
    if style is None:
        if any(word in label for word in ("delete", "ban", "mute", "close", "stop", "off", "remove", "lock")):
            style = "danger"
        elif any(word in label for word in ("add", "help", "start", "on", "save", "owner", "back", "home")):
            style = "success"
        else:
            style = "primary"
    kwargs["style"] = _STYLES.get(style, _STYLES["primary"])
    return InlineKeyboardButton(stylize_text(text), *args, **kwargs)

async def reply_styled(message, text, **kwargs):
    return await message.reply_text(stylize_text(text), **kwargs)
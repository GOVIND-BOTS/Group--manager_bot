# GOVIND Group Manager Bot

A Telegram group-management bot with an interactive, Group Help-inspired settings dashboard.

## Features
- /start with Owner, Add to Group, Group/Support and Updates links.
- Moderation: /ban, /unban, /mute, /unmute.
- Global lists: /gban, /ungban, /gmute, /ungmute (enforced only in groups where the bot is present).
- /help, /commands, /id, /settings.
- Settings categories: Regulation, Anti-Spam, Welcome, Anti-Flood, Goodbye, Alphabets, Captcha, Checks, @Admin, Blocks, Media, Porn, Warns, Night, Tag, Link, Guardian Bot, Approval Mode, Deleting Messages, Language and Other.
- Per-group ON/OFF switches with admin-only callback checks.
- Implemented protections include link blocking, forward/poll/contact/location blocking, media blocking, CAPS filtering, anti-flood mute, repeated-message filtering, anti-bot action, welcome/goodbye and service-message cleanup.
- Existing Bio Link Warning, /scanbio and /resetbiowarn are retained. The Checks switch controls live bio-link enforcement.

## Required environment variables
Set these in your hosting provider. Do not commit real credentials.
- API_ID
- API_HASH
- BOT_TOKEN
- OWNER_ID

Optional: OWNER_URL, GROUP_URL, CHANNEL_URL, BOT_USERNAME. See .env.example. Credentials are not hardcoded in source.

## Setup
1. Create a bot with @BotFather.
2. Get API_ID and API_HASH from https://my.telegram.org.
3. Install dependencies: pip install -r requirements.txt.
4. Set the required environment variables.
5. Start with python bot.py.

## Group settings
Promote the bot to administrator, then send /settings in the group. Select a category and tap a setting to switch it ON or OFF. The bot checks that the person pressing a settings button is a group administrator.

Settings are stored per group in group_settings.json; global moderation lists are stored in moderation_data.json. These are local JSON files. On hosts with ephemeral filesystems, use a persistent disk or move storage to a database before relying on settings across redeployments.

## Deployment
- Render: use a Background Worker with build command pip install -r requirements.txt and start command python bot.py.
- VPS: install requirements and run python bot.py under systemd or tmux.
- Heroku-compatible hosts: use the included Procfile and set the same environment variables.

## Telegram permissions
For full moderation, grant the bot Delete Messages, Ban Users and Restrict Members. Disable privacy mode in @BotFather if you want it to inspect ordinary group messages for anti-spam and link protection.

## Important security note
If a bot token has ever been committed to a public repository, revoke it with @BotFather and create a new one. Removing it from the latest source does not remove it from Git history.

## Limitations
Some displayed categories are currently dashboard placeholders and do not yet enforce a complete Group Help-equivalent feature set (for example, full captcha, approval workflow, night schedules and advanced guardian rules). These need their own implementation before being treated as active protections.

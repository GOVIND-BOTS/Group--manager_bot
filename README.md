# GOVIND Group Manager Bot

A Telegram group-management bot with an interactive, Group Help-inspired settings dashboard.

## Features
- /start with Owner, Add to Group, Group/Support and Updates links.
- Moderation: /ban, /unban, /mute, /unmute.
- Per-group blockword and phrase moderation: `/addblocklist word [reason]`, `/addblocklist "two word phrase" [reason]`, `/blocklist`, `/rmblocklist "phrase"`, `/clearblocklist`. Matching member messages are deleted; admins are exempt. Entries persist in MongoDB.
- Global lists: /gban, /ungban, /gmute, /ungmute (enforced only in groups where the bot is present).
- /help, /commands, /id, /settings.
- Start panel repository button with configurable GitHub repository URL (`REPO_URL` or `/setrepo`).
- Owner-only `/addvar` media panel: configure separate START, HELP and REPO photo/video panels; settings persist in MongoDB and support individual reset.
- Warning system: /warn, /unwarn, /warns, /setwarnlimit, /setwarnduration.
- Admin management: `/promote @username [title]` or reply with `/promote [title]` to open the rights panel; a supplied title (up to 16 characters) is applied after confirmation. `/admin` is an alias of `/promote`. Use `/demote @username` or reply with `/demote` to remove admin rights; `/unadmin` is an alias. `/title [title]` by reply, or `/title @username [title]`, sets or clears an existing administrator's custom title. The requester and bot need Add New Admins permission; the group owner cannot be demoted.
- Welcome customization: /welcome, /setwelcome, /setwelcomeimage, /setwelcomebutton and clear commands.
- Personal bot clones: /clone, /addclone, /myclones, /stopclone. Tokens are encrypted at rest.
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
- MONGODB_URI
- CLONE_ENCRYPTION_KEY (needed only for personal bot clones)

Optional: MONGODB_DATABASE (default: group_manager), OWNER_URL, GROUP_URL, CHANNEL_URL, REPO_URL, BOT_USERNAME. See .env.example. See .env.example. Credentials are not hardcoded in source.

## Setup
1. Create a bot with @BotFather.
2. Get API_ID and API_HASH from https://my.telegram.org.
3. Install dependencies: pip install -r requirements.txt.
4. Set the required environment variables.
5. Start with python bot.py.

## Personal bot clones
1. Generate a Fernet key: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. Set `CLONE_ENCRYPTION_KEY` in Railway. Keep it private and do not rotate it unless you re-encrypt the stored clone tokens.
3. Mount a Railway Volume at `/app/data`, then set `BOT_DATA_DIR=/app/data` and `CLONE_DB_PATH=/app/data/clones.sqlite3`.
4. Users send `/clone` in private, create a bot with @BotFather, then send `/addclone TOKEN`. The token message is deleted after receipt and the token is stored encrypted. Each user can register up to three bots.
5. Use `/myclones` and `/stopclone BOT_ID` to manage personal bots.

The clone manager starts child bot processes inside the same Railway service. The persistent volume is required to retain encrypted clone tokens in SQLite. Each clone's group and welcome settings are stored separately in MongoDB using its BOT_INSTANCE_ID.

## Bot presentation settings
In the bot's private chat, the owner can use `/addvar` and select START, HELP or REPO, then send a photo or video. Use `/setrepo https://github.com/owner/repository` to change the repository destination. Use the reset controls in `/addvar` to restore default media. The settings are saved in MongoDB and survive restarts.

## Group settings
Promote the bot to administrator, then send /settings in the group. Select a category and tap a setting to switch it ON or OFF. The bot checks that the person pressing a settings button is a group administrator.

To promote a member, use `/promote @username [title]` or reply to their message with `/promote [title]`. A title is optional and is applied only after you confirm the interactive rights panel. You can also use `/admin` as an alias. To remove admin rights, use `/demote @username` or reply with `/demote`; `/unadmin` is an alias. For an existing admin, reply with `/title Custom Title` to set a title or `/title` to clear it; alternatively use `/title @username Custom Title` or `/title @username`. Titles are limited to 16 characters. Both the command user and the bot must have Add New Admins permission. The promotion panel is restricted to the admin who opened it and expires after 10 minutes. Rights unavailable in the installed PyrogramMod version are not displayed.

All persistent bot state is stored in MongoDB: per-group settings, welcome text/images/buttons, global moderation lists, warning settings, bio-link warning counts and scan-notification history. Data is isolated by BOT_INSTANCE_ID, so personal clones do not overwrite the main bot's state.

Set MONGODB_URI to your MongoDB Atlas connection string and optionally set MONGODB_DATABASE (default: group_manager). The bot checks the database connection at startup and stops with a clear error if MongoDB is unavailable; it will not silently fall back to temporary local storage. On first startup, existing local JSON data is imported into MongoDB when the corresponding database record does not already exist. Keep the same MongoDB database and credentials across redeployments.

## Deployment

For the portable Dockerfile and Docker Compose setup, see [DEPLOYMENT.md](DEPLOYMENT.md).
- Render: use a Background Worker with build command pip install -r requirements.txt and start command python bot.py.
- VPS: install requirements and run python bot.py under systemd or tmux.
- Heroku-compatible hosts: use the included Procfile and set the same environment variables.

## Telegram permissions
For full moderation, grant the bot Delete Messages, Ban Users and Restrict Members. Disable privacy mode in @BotFather if you want it to inspect ordinary group messages for anti-spam and link protection.

## Important security note
If a bot token has ever been committed to a public repository, revoke it with @BotFather and create a new one. Removing it from the latest source does not remove it from Git history.

## Limitations
Some displayed categories are currently dashboard placeholders and do not yet enforce a complete Group Help-equivalent feature set (for example, full captcha, approval workflow, night schedules and advanced guardian rules). These need their own implementation before being treated as active protections.

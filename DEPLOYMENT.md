# Team ICC Manager Bot deployment

This repository includes a Docker image and Docker Compose configuration.
Use them on any host that supports long-running Docker containers. Static
website hosting is not suitable for a Telegram bot worker.

## Requirements

- Docker Engine and Docker Compose v2 (recommended), or Dockerfile support.
- A reachable MongoDB database.
- Telegram API ID, API hash, bot token and owner Telegram ID.

## Docker Compose (VPS / Oracle Cloud / any Docker host)

1. Clone this repository.
2. Copy `.env.example` to `.env`.
3. Fill in the required values in `.env`. Keep credentials private.
4. Start the bot:

```bash
docker compose up -d --build
```

5. View logs:

```bash
docker compose logs -f group-manager
```

6. Update after pulling new code:

```bash
git pull
docker compose up -d --build
```

Stop with `docker compose down`. The named data volume remains available
unless you explicitly remove it using `docker compose down -v`.

## Railway / Render / Koyeb / other container platforms

- Connect the repository and choose Dockerfile deployment.
- Configure the variables from `.env.example` in the provider's environment
  or secret settings.
- Run as a background worker / always-on service, not a static website.
- For clone support, attach persistent storage at `/app/data`; the included
  Compose file already mounts a persistent named volume there.
- Keep the same MongoDB database and credentials between deployments.

## Required environment

- `API_ID`
- `API_HASH`
- `BOT_TOKEN`
- `OWNER_ID`
- `MONGODB_URI`

`MONGODB_DATABASE`, `OWNER_URL`, `GROUP_URL`, `CHANNEL_URL`,
`REPO_URL`, and `BOT_USERNAME` are optional. Set
`CLONE_ENCRYPTION_KEY` only if personal bot clones are required. Generate
a Fernet key with:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Do not change the encryption key after clone tokens have been stored unless
you have re-encrypted those tokens. Never commit a real `.env` file.

## Persistence and limitations

- Group settings and moderation state are stored in MongoDB.
- The `/app/data` volume stores encrypted clone-token SQLite data and local
  JSON compatibility data. Keep it persistent if you use personal clones.
- The bot does not need an inbound HTTP port; it connects to Telegram.
- Free plans can sleep, restart, or impose CPU/RAM limits. Docker support
  alone does not guarantee 24/7 uptime.

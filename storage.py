"""MongoDB-backed persistent state for the Group Manager bot.

Each bot/clone has an isolated namespace via BOT_INSTANCE_ID.
"""
import copy
import os
import re
import atexit
import logging
from concurrent.futures import ThreadPoolExecutor

from pymongo import MongoClient

LOGGER = logging.getLogger(__name__)
_WRITE_QUEUE = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mongo-state")

MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
if not MONGODB_URI:
    raise RuntimeError(
        "MONGODB_URI is required. Add your MongoDB connection string in Railway Variables."
    )

INSTANCE_ID = re.sub(r"[^A-Za-z0-9_-]", "_", os.getenv("BOT_INSTANCE_ID", "main"))
DATABASE_NAME = os.getenv("MONGODB_DATABASE", "group_manager").strip() or "group_manager"

_client = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=4000,
    connectTimeoutMS=4000,
    socketTimeoutMS=8000,
    retryWrites=True,
)
# Fail at startup instead of silently running with temporary, non-persistent storage.
_client.admin.command("ping")
_collection = _client[DATABASE_NAME]["bot_state"]


def load_state(key, fallback):
    """Load a state document, migrating the provided legacy JSON state once."""
    document_id = f"{INSTANCE_ID}:{key}"
    document = _collection.find_one({"_id": document_id})
    if document is not None:
        return copy.deepcopy(document.get("data", fallback))
    initial = copy.deepcopy(fallback)
    _collection.update_one(
        {"_id": document_id},
        {"$setOnInsert": {"data": initial}},
        upsert=True,
    )
    # Re-read in case another process initialized the same document concurrently.
    document = _collection.find_one({"_id": document_id})
    return copy.deepcopy(document.get("data", initial)) if document else initial


def _write_state(key, snapshot):
    """Persist a detached snapshot without blocking Telegram's event loop."""
    try:
        _collection.update_one(
            {"_id": f"{INSTANCE_ID}:{key}"},
            {"$set": {"data": snapshot}},
            upsert=True,
        )
    except Exception:
        LOGGER.exception("MongoDB state write failed for %s", key)


def save_state(key, data):
    """Queue an ordered MongoDB write so message handlers never wait on I/O."""
    snapshot = copy.deepcopy(data)
    _WRITE_QUEUE.submit(_write_state, key, snapshot)


def _close_writer():
    _WRITE_QUEUE.shutdown(wait=True)


atexit.register(_close_writer)

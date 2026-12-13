"""MongoDB-backed persistent state for the Group Manager bot.

Each bot/clone has an isolated namespace via BOT_INSTANCE_ID.
"""
import copy
import os
import re

from pymongo import MongoClient

MONGODB_URI = os.getenv("MONGODB_URI", "").strip()
if not MONGODB_URI:
    raise RuntimeError(
        "MONGODB_URI is required. Add your MongoDB connection string in Railway Variables."
    )

INSTANCE_ID = re.sub(r"[^A-Za-z0-9_-]", "_", os.getenv("BOT_INSTANCE_ID", "main"))
DATABASE_NAME = os.getenv("MONGODB_DATABASE", "group_manager").strip() or "group_manager"

_client = MongoClient(
    MONGODB_URI,
    serverSelectionTimeoutMS=10000,
    connectTimeoutMS=10000,
    socketTimeoutMS=20000,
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


def save_state(key, data):
    """Atomically replace one state document."""
    _collection.update_one(
        {"_id": f"{INSTANCE_ID}:{key}"},
        {"$set": {"data": copy.deepcopy(data)}},
        upsert=True,
    )

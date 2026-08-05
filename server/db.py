import os

from pymongo import ASCENDING, MongoClient
from pymongo.errors import ConfigurationError

_client = None
_db = None


def get_db():
    global _client, _db
    if _db is not None:
        return _db

    uri = os.environ.get("MONGODB_URI")
    if not uri:
        raise RuntimeError(
            "MONGODB_URI is not set. Copy server/.env.example to server/.env "
            "and fill in your MongoDB Atlas connection string."
        )

    try:
        _client = MongoClient(uri)
        _client.admin.command("ping")
    except ConfigurationError as exc:
        raise RuntimeError("Invalid MONGODB_URI: {0}".format(exc))

    _db = _client[os.environ.get("MONGODB_DB", "naruto_fan_club")]
    _ensure_indexes(_db)
    return _db


def _ensure_indexes(db):
    db.users.create_index([("username", ASCENDING)], unique=True)
    db.friendships.create_index([("user_a", ASCENDING), ("user_b", ASCENDING)], unique=True)
    db.matches.create_index([("match_id", ASCENDING)], unique=True)


def friendship_key(user1, user2):
    """Friendships are stored with the two usernames sorted so a pair only ever has one doc."""
    return tuple(sorted((user1, user2)))

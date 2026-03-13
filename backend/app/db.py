from pymongo import MongoClient
from app.config import settings


_client = None
_db = None


def connect_db():
    global _client, _db
    if not settings.mongodb_uri:
        raise RuntimeError("MONGODB_URI is missing in .env")
    _client = MongoClient(settings.mongodb_uri)
    _db = _client[settings.mongodb_db_name]
    _client.admin.command("ping")
    print("MongoDB connected")
    return _db


def get_db():
    if _db is None:
        return connect_db()
    return _db

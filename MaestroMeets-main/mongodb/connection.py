"""
MongoDB Atlas Connection Module
Connects to the 'complete-backend' cluster and provides
access to the 'medinsight_db' database.
"""

import os
import sys
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

# ── Load .env if not already loaded ──
_ROOT = os.path.dirname(os.path.dirname(__file__))
_ENV_PATH = os.path.join(_ROOT, ".env")

def _ensure_env():
    """Simple .env loader (same approach as main.py)."""
    if not os.path.exists(_ENV_PATH):
        return
    try:
        with open(_ENV_PATH, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key = k.strip()
                val = v.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
    except Exception:
        pass

_ensure_env()

# ── Connection ──
MONGODB_URI = os.getenv("MONGODB_URI", "")
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME", "medinsight_db")

_client = None
_db = None


def get_client():
    """Get or create the MongoClient singleton."""
    global _client
    if _client is None:
        if not MONGODB_URI:
            raise RuntimeError(
                "MONGODB_URI not set. Add it to .env file."
            )
        _client = MongoClient(
            MONGODB_URI,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            tls=True,
            tlsAllowInvalidCertificates=False,
        )
    return _client


def get_database():
    """Get the application database."""
    global _db
    if _db is None:
        client = get_client()
        _db = client[MONGODB_DB_NAME]
    return _db


def check_connection() -> dict:
    """Test MongoDB connectivity. Returns status dict."""
    try:
        client = get_client()
        client.admin.command("ping")
        return {
            "connected": True,
            "database": MONGODB_DB_NAME,
            "message": "MongoDB Atlas connection successful",
        }
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        return {
            "connected": False,
            "database": MONGODB_DB_NAME,
            "message": f"MongoDB connection failed: {e}",
        }
    except Exception as e:
        return {
            "connected": False,
            "database": MONGODB_DB_NAME,
            "message": f"Unexpected error: {e}",
        }

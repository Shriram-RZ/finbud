# db.py
import os
from typing import Optional
from bson.errors import InvalidId
from bson.objectid import ObjectId
import motor.motor_asyncio
import platform

# Load environment variables from a .env file if present
try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass

# Prefer localhost for local development; allow override via env.
_raw_url = os.getenv("MONGO_URL")
if not _raw_url or _raw_url.strip() == "":
    _raw_url = "mongodb://localhost:27017"

# If the URL points to the Docker service name "mongo" but we're likely not in a container,
# rewrite to localhost to avoid DNS failures on Windows/macOS hosts.
try:
    is_windows = os.name == "nt" or platform.system().lower().startswith("win")
    if "mongodb://mongo" in _raw_url and is_windows:
        _raw_url = _raw_url.replace("mongodb://mongo", "mongodb://localhost")
except Exception:
    # Fallback silently if any detection fails
    pass

MONGO_URL = _raw_url

# Create Motor client
client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL)
db = client["finbud_db"]

# helpers

def objid_to_str(d: Optional[dict]):
    if not d:
        return d
    _id = d.get("_id")
    if _id is not None:
        d["id"] = str(_id)
        d.pop("_id", None)
    return d


def to_object_id(s: str) -> Optional[ObjectId]:
    """Safely convert string to ObjectId. Returns None if invalid."""
    if not s:
        return None
    try:
        return ObjectId(s)
    except (InvalidId, Exception):
        return None

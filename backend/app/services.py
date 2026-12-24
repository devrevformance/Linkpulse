import json
import logging
from datetime import datetime, timezone

from pymongo import MongoClient
from redis import Redis
from redis.exceptions import RedisError
from pymongo.errors import PyMongoError

from .config import REDIS_URL, MONGO_URL, CACHE_TTL, CREATE_LIMIT
from .core import browser_name

log = logging.getLogger(__name__)
redis = Redis.from_url(REDIS_URL, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
mongo = MongoClient(MONGO_URL, serverSelectionTimeoutMS=2000, tz_aware=True)
events = mongo.linkpulse.clicks

# Increment and set expiry atomically in a fixed one-minute window.
RATE_SCRIPT = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return count
"""


def cache_get(code):
    try:
        value = redis.get(f"link:{code}")
        return json.loads(value) if value else None
    except (RedisError, ValueError):
        log.warning("Redis unavailable or invalid cache entry; using PostgreSQL")
        return None


def cache_set(code, mapping):
    try:
        redis.setex(f"link:{code}", CACHE_TTL, json.dumps(mapping))
    except RedisError:
        log.warning("Could not cache link")


def invalidate(code):
    try:
        redis.delete(f"link:{code}")
    except RedisError:
        log.warning("Cache invalidation failed; cached URL may persist until TTL")


def allow_create(user_id):
    try:
        return int(redis.eval(RATE_SCRIPT, 1, f"rate:create:{user_id}", 60)) <= CREATE_LIMIT
    except RedisError:
        # Local learning project: available even when cache is offline.
        log.warning("Rate limiter unavailable")
        return True


def record_click(code, link_id, owner_id, agent):
    try:
        events.insert_one({
            "code": code,
            "link_id": link_id,
            "owner_id": owner_id,
            "timestamp": datetime.now(timezone.utc),
            "browser": browser_name(agent),
        })
    except PyMongoError:
        log.warning("Click event could not be recorded")


def init_indexes():
    events.create_index([("owner_id", 1), ("timestamp", -1)])
    events.create_index([("link_id", 1)])

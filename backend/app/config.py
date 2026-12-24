import os

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "linkpulse-dev-password")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
JWT_SECRET = os.getenv("JWT_SECRET", "development-only-linkpulse-change-this-secret")
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "300"))
CREATE_LIMIT = int(os.getenv("CREATE_LIMIT_PER_MINUTE", "20"))
TOKEN_HOURS = 12

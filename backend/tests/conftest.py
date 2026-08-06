import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_SECRET_KEY", "test-only-secret-key-do-not-use-32-bytes")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://agent:agent@localhost:5433/agent")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

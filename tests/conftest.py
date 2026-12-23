import os

# Test values, set before the app is imported so get_settings() succeeds.
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("SESSION_SECRET", "test-secret")

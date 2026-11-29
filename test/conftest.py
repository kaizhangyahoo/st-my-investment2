import os

# Keep existing functional tests running without requiring Bearer tokens on every request;
# auth-specific tests explicitly override settings.DISABLE_AUTH = False.
os.environ.setdefault("DISABLE_AUTH", "true")

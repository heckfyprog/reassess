import os

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("WEB_PORT", "8000"))

_TRUTHY = frozenset({"1", "true", "yes", "on"})


def is_dev_enabled() -> bool:
    return os.getenv("REASSESS_DEV", "").strip().lower() in _TRUTHY

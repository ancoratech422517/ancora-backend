import os
from urllib.parse import urlsplit


CAPACITOR_ORIGINS = ("capacitor://localhost", "https://localhost")


def configured_frontend_origin(frontend_url=None):
    frontend_url = frontend_url if frontend_url is not None else os.getenv("FRONTEND_URL")
    if not frontend_url:
        return None

    try:
        parsed = urlsplit(frontend_url.strip())
        scheme = parsed.scheme.lower()
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise RuntimeError("FRONTEND_URL must be a valid HTTP(S) URL.") from error

    if scheme not in {"http", "https"} or not hostname or parsed.username or parsed.password:
        raise RuntimeError("FRONTEND_URL must be an absolute HTTP(S) URL.")

    hostname = f"[{hostname.lower()}]" if ":" in hostname else hostname.lower()
    if (scheme, port) in {("http", 80), ("https", 443)}:
        port = None
    authority = f"{hostname}:{port}" if port is not None else hostname
    return f"{scheme}://{authority}"

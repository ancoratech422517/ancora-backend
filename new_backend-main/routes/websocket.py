import os

from flask_socketio import SocketIO
from service.frontend_origin import CAPACITOR_ORIGINS, configured_frontend_origin


CORS_ALLOWED_ORIGINS = [
    *CAPACITOR_ORIGINS,
    "https://ancora-oficial-ao.netlify.app",
    "https://ancora-ecommerc-tawny.vercel.app",
]
frontend_origin = configured_frontend_origin()
if frontend_origin and frontend_origin not in CORS_ALLOWED_ORIGINS:
    CORS_ALLOWED_ORIGINS.append(frontend_origin)
if os.environ.get("DEBUG", "False").strip().lower() in {"1", "true", "yes"}:
    CORS_ALLOWED_ORIGINS.extend([
        "http://localhost:5173",
        "http://127.0.0.1:5000",
        "http://192.168.11.1:5173",
        "http://10.140.176.115:5173",
    ])

debug_enabled = os.environ.get("DEBUG", "False").strip().lower() in {
    "1",
    "true",
    "yes",
}

socketio = SocketIO(
    logger=debug_enabled,
    engineio_logger=debug_enabled,
    async_mode="gevent",
    cors_allowed_origins=CORS_ALLOWED_ORIGINS,
    message_queue=os.environ.get("REDIS_URL") or None,
    channel="ancora",
)
import hmac
import os
import re
from urllib.parse import urlsplit

from datetime import timedelta
from dotenv import load_dotenv

if os.getenv("ENVIRONMENT") != "production":
    load_dotenv()


class Config:

    SECRET_KEY = os.getenv("SECRET_KEY")

    if not SECRET_KEY or len(SECRET_KEY) < 32:
        raise RuntimeError("Set a secure SECRET_KEY in .env")

    DEBUG = os.getenv("FLASK_DEBUG", "False").lower() == "true"

    APP_NAME = os.getenv("APP_NAME", "FoodExpress")

    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")

    TRUST_NGINX = os.getenv("TRUST_NGINX", "false").lower() == "true"
    # Cookies on 127.0.0.1 are shared across ports. Isolate laptop cloud sessions.
    if ENVIRONMENT == "cloud":
        SESSION_COOKIE_NAME = "foodexpress_cloud"
        SECRET_KEY = hmac.digest(
            SECRET_KEY.encode(), b"foodexpress.cloud.session", "sha256"
        )
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SESSION_COOKIE_SECURE = ENVIRONMENT == "production"
    FOODEXPRESS_ORIGIN = None
    PUBLIC_IP_ORIGIN = None
    if ENVIRONMENT == "production":
        FOODEXPRESS_ORIGIN = os.getenv("FOODEXPRESS_ORIGIN", "")
        if not re.fullmatch(
            r"https://(?:localhost:8443|(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63})",
            FOODEXPRESS_ORIGIN,
        ):
            raise RuntimeError(
                "Set FOODEXPRESS_ORIGIN to the exact production HTTPS origin"
            )
        TRUSTED_HOSTS = [urlsplit(FOODEXPRESS_ORIGIN).hostname]
        public_ip = os.getenv("FOODEXPRESS_PUBLIC_IP")
        if public_ip:
            if (
                public_ip != "16.113.193.181"
                or FOODEXPRESS_ORIGIN != "https://localhost:8443"
            ):
                raise RuntimeError(
                    "Unexpected public IP or missing private tunnel origin"
                )
            PUBLIC_IP_ORIGIN = "https://" + public_ip
            TRUSTED_HOSTS.append(public_ip)
        SESSION_COOKIE_NAME = "__Host-foodexpress"
        SESSION_COOKIE_PATH = "/"

    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)

    SESSION_REFRESH_EACH_REQUEST = False

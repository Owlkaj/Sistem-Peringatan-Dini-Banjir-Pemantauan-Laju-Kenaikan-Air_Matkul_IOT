import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    app_title: str = "API Pemantauan Hidrologi & Peringatan Dini Banjir — DAS Air Bengkulu"
    app_version: str = "1.0.0"

    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret-kel05-unib-2026-change-in-prod")
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

    device_api_key: str = os.getenv("DEVICE_API_KEY", "dev-esp32-kel05-secret-key")
    sqlite_db_path: Path = Path(os.getenv("SQLITE_DB_PATH", str(BASE_DIR / "hydrology.db")))

    influxdb_url: str = os.getenv("INFLUXDB_URL", "")
    influxdb_token: str = os.getenv("INFLUXDB_TOKEN", "")
    influxdb_org: str = os.getenv("INFLUXDB_ORG", "unib-iot")
    influxdb_bucket: str = os.getenv("INFLUXDB_BUCKET", "banjir_telemetry")
    raw_retention_days: int = int(os.getenv("INFLUXDB_RETENTION_DAYS", "30"))
    hourly_retention_days: int = int(os.getenv("HOURLY_AGG_RETENTION_DAYS", "365"))

    mqtt_enabled: bool = os.getenv("MQTT_ENABLED", "false").lower() == "true"
    mqtt_host: str = os.getenv("MQTT_HOST", "127.0.0.1")
    mqtt_port: int = int(os.getenv("MQTT_PORT", "1883"))
    mqtt_user: str = os.getenv("MQTT_USER", "")
    mqtt_pass: str = os.getenv("MQTT_PASS", "")
    mqtt_use_tls: bool = os.getenv("MQTT_USE_TLS", "false").lower() == "true"
    mqtt_ca_cert: str = os.getenv("MQTT_CA_CERT", "")
    mqtt_client_cert: str = os.getenv("MQTT_CLIENT_CERT", "")
    mqtt_client_key: str = os.getenv("MQTT_CLIENT_KEY", "")

    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")

    alert_cooldown_sec: int = int(os.getenv("ALERT_COOLDOWN_SEC", "60"))


settings = Settings()

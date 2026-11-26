import json
import ssl
from typing import Any, Callable, Dict, Optional

import paho.mqtt.client as mqtt

from .alerting import AlertEngine
from .config import settings
from .schemas import TelemetryIn, TelemetryOut
from .storage import TimeSeriesRepository


class MQTTIngestionService:
    """Subscriber MQTT yang memvalidasi payload JSON, menyimpan ke DB, dan mengirim perintah ke node ESP32."""

    def __init__(
        self,
        repo: TimeSeriesRepository,
        alert_engine: AlertEngine,
        on_telemetry: Optional[Callable[[TelemetryOut], None]] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        self.repo = repo
        self.alert_engine = alert_engine
        self.on_telemetry = on_telemetry
        self.enabled = settings.mqtt_enabled if enabled is None else enabled
        self.connected = False
        self._client: Optional[mqtt.Client] = None

    def start(self) -> None:
        if not self.enabled:
            return

        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="backend-ingestor-kel05",
        )
        if settings.mqtt_user:
            client.username_pw_set(settings.mqtt_user, settings.mqtt_pass)

        if settings.mqtt_use_tls and settings.mqtt_ca_cert:
            client.tls_set(
                ca_certs=settings.mqtt_ca_cert,
                certfile=settings.mqtt_client_cert or None,
                keyfile=settings.mqtt_client_key or None,
                tls_version=ssl.PROTOCOL_TLS_CLIENT,
            )

        def on_connect(cli, userdata, flags, reason_code, properties):
            self.connected = (reason_code == 0)
            if self.connected:
                cli.subscribe("unib/iot/kel05/banjir/+/telemetry", qos=1)

        def on_disconnect(cli, userdata, disconnect_flags, reason_code, properties):
            self.connected = False

        def on_message(cli, userdata, msg):
            try:
                raw = msg.payload.decode("utf-8", errors="ignore")
                data = json.loads(raw)
                item_in = TelemetryIn(**data)
                saved = self.repo.insert_telemetry(item_in)
                self.alert_engine.evaluate(saved)
                if self.on_telemetry is not None:
                    self.on_telemetry(saved)
            except Exception:
                pass

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.reconnect_delay_set(min_delay=2, max_delay=20)

        try:
            client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
            client.loop_start()
            self._client = client
        except OSError:
            self.connected = False

    def publish_command(self, device_id: str, payload: Dict[str, Any]) -> bool:
        topic = f"unib/iot/kel05/banjir/{device_id}/command"
        if self._client is not None and self.connected:
            info = self._client.publish(topic, json.dumps(payload), qos=1)
            return info.rc == mqtt.MQTT_ERR_SUCCESS
        return False

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
            self._client = None
        self.connected = False

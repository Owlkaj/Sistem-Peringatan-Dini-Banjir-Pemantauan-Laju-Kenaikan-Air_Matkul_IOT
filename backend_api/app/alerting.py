import threading
import time
from typing import Dict, List, Optional, Tuple

import requests

from .config import settings
from .schemas import AlertOut, TelemetryOut
from .storage import TimeSeriesRepository


class AlertEngine:
    """Mesin evaluasi peringatan dini banjir & notifikasi Telegram dengan deduplikasi cooldown."""

    def __init__(self, repo: TimeSeriesRepository, cooldown_sec: Optional[int] = None) -> None:
        self.repo = repo
        self.cooldown_sec = settings.alert_cooldown_sec if cooldown_sec is None else cooldown_sec
        self._last_fired: Dict[Tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def _should_fire(self, device_id: str, category: str) -> bool:
        if self.cooldown_sec <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            prev = self._last_fired.get((device_id, category))
            if prev is not None and (now - prev) < self.cooldown_sec:
                return False
            self._last_fired[(device_id, category)] = now
            return True

    @staticmethod
    def _dispatch_telegram(message: str) -> None:
        if not (settings.telegram_bot_token and settings.telegram_chat_id):
            return
        url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
        try:
            requests.post(
                url,
                json={"chat_id": settings.telegram_chat_id, "text": message},
                timeout=2.5,
            )
        except requests.RequestException:
            pass

    def evaluate(self, item: TelemetryOut) -> List[AlertOut]:
        triggered: List[AlertOut] = []

        if item.status_code == 2:
            if self._should_fire(item.device_id, "LEVEL_BAHAYA"):
                msg = (
                    f"[BAHAYA BANJIR] {item.device_id} ({item.location}): "
                    f"Tinggi air {item.tinggi_air_cm:.1f} cm (>= 70.0 cm), laju {item.laju_cm_menit:.1f} cm/mnt."
                )
                alert = self.repo.insert_alert(
                    item.device_id, "CRITICAL", "LEVEL_BAHAYA", msg, item.tinggi_air_cm, item.laju_cm_menit
                )
                triggered.append(alert)
                threading.Thread(target=self._dispatch_telegram, args=(msg,), daemon=True).start()

        elif item.status_code == 1:
            if self._should_fire(item.device_id, "LEVEL_WASPADA"):
                msg = (
                    f"[WASPADA] {item.device_id} ({item.location}): "
                    f"Tinggi air {item.tinggi_air_cm:.1f} cm (40.0 - 69.9 cm), laju {item.laju_cm_menit:.1f} cm/mnt."
                )
                alert = self.repo.insert_alert(
                    item.device_id, "WARNING", "LEVEL_WASPADA", msg, item.tinggi_air_cm, item.laju_cm_menit
                )
                triggered.append(alert)
                threading.Thread(target=self._dispatch_telegram, args=(msg,), daemon=True).start()

        if item.laju_cm_menit >= 30.0:
            if self._should_fire(item.device_id, "RATE_OF_RISE_ANOMALY"):
                msg = (
                    f"[ANOMALI LAJU CEPAT] {item.device_id}: Kenaikan muka air "
                    f"{item.laju_cm_menit:.1f} cm/menit (ambang >= 30.0 cm/menit)."
                )
                alert = self.repo.insert_alert(
                    item.device_id,
                    "ANOMALY",
                    "RATE_OF_RISE_ANOMALY",
                    msg,
                    item.tinggi_air_cm,
                    item.laju_cm_menit,
                )
                triggered.append(alert)

        if item.suhu_c is not None and item.suhu_c >= 35.0:
            if self._should_fire(item.device_id, "HIGH_AMBIENT_TEMP"):
                msg = (
                    f"[SUHU EKSTREM] {item.device_id}: Suhu pos pantau {item.suhu_c:.1f} C (>= 35.0 C)."
                )
                alert = self.repo.insert_alert(
                    item.device_id,
                    "WEATHER",
                    "HIGH_AMBIENT_TEMP",
                    msg,
                    item.tinggi_air_cm,
                    item.laju_cm_menit,
                )
                triggered.append(alert)

        return triggered

from typing import Any, List, Literal, Optional, Union
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., examples=["admin"])
    password: str = Field(..., examples=["admin123"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    role: str
    username: str


class UserProfile(BaseModel):
    username: str
    full_name: str
    role: str


class TelemetryIn(BaseModel):
    device_id: str = Field(default="esp32-unib-kel05-node01", examples=["esp32-unib-kel05-node01"])
    location: str = Field(default="das-air-bengkulu-pos01", examples=["das-air-bengkulu-pos01"])
    seq: int = Field(default=0, ge=0, examples=[42])
    uptime_ms: int = Field(default=0, ge=0, examples=[42000])
    jarak_cm: float = Field(..., ge=0.0, le=500.0, examples=[48.0])
    tinggi_air_cm: float = Field(..., ge=0.0, le=500.0, examples=[52.0])
    laju_cm_menit: float = Field(default=0.0, examples=[12.5])
    info_laju: str = Field(default="STABIL", examples=["NAIK"])
    suhu_c: Optional[float] = Field(default=None, ge=-20.0, le=80.0, examples=[29.4])
    kelembaban_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0, examples=[81.2])
    status_code: int = Field(..., ge=0, le=2, examples=[1])
    status: Literal["AMAN", "WASPADA", "BAHAYA"] = Field(..., examples=["WASPADA"])
    buzzer_muted: bool = Field(default=False)
    protocol: str = Field(default="http", examples=["mqtt"])
    timestamp: Optional[str] = Field(default=None, description="ISO-8601 UTC timestamp")


class TelemetryOut(TelemetryIn):
    id: int
    received_at: str


class AlertOut(BaseModel):
    id: int
    device_id: str
    severity: Literal["WARNING", "CRITICAL", "ANOMALY", "WEATHER"]
    category: str
    message: str
    tinggi_air_cm: float
    laju_cm_menit: float
    created_at: str
    acknowledged: bool
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[str] = None


class AggregatedBucket(BaseModel):
    bucket_start: str
    avg_tinggi_cm: float
    max_tinggi_cm: float
    min_tinggi_cm: float
    avg_laju_cm_menit: float
    avg_suhu_c: Optional[float] = None
    avg_kelembaban_pct: Optional[float] = None
    sample_count: int


class AnalyticsSummary(BaseModel):
    device_id: str
    window_minutes: int
    sample_count: int
    current_tinggi_cm: float
    min_tinggi_cm: float
    max_tinggi_cm: float
    avg_tinggi_cm: float
    peak_laju_cm_menit: float
    avg_suhu_c: Optional[float] = None
    avg_kelembaban_pct: Optional[float] = None
    eta_waspada_menit: Optional[float] = None
    eta_bahaya_menit: Optional[float] = None
    buckets: List[AggregatedBucket]


class CommandIn(BaseModel):
    cmd: Literal["mute_buzzer", "set_interval", "reset_alarm"]
    value: Union[bool, int, str] = Field(default=True, examples=[True])


class CommandAckOut(BaseModel):
    device_id: str
    cmd: str
    value: Any
    dispatched_via: str
    topic: str
    sent_at: str


class RetentionPolicyOut(BaseModel):
    raw_retention_days: int
    hourly_aggregate_retention_days: int
    storage_backend: str
    influxdb_connected: bool
    total_telemetry_rows: int
    total_hourly_buckets: int
    total_alerts: int


class RetentionApplyOut(BaseModel):
    aggregated_buckets: int
    purged_raw_rows: int
    purged_agg_rows: int
    applied_at: str

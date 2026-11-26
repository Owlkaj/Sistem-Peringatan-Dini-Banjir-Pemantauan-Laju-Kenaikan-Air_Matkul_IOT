import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

from .alerting import AlertEngine
from .auth import (
    authenticate_user,
    create_access_token,
    get_current_user,
    require_roles,
    verify_ingest_auth,
)
from .config import settings
from .mqtt_subscriber import MQTTIngestionService
from .schemas import (
    AlertOut,
    AnalyticsSummary,
    CommandAckOut,
    CommandIn,
    LoginRequest,
    RetentionApplyOut,
    RetentionPolicyOut,
    TelemetryIn,
    TelemetryOut,
    TokenResponse,
    UserProfile,
)
from .storage import TimeSeriesRepository

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DASHBOARD_PATH = ROOT_DIR / "dashboard" / "index.html"


def create_app(
    db_path: Optional[Path] = None,
    mqtt_enabled: Optional[bool] = None,
    alert_cooldown_sec: Optional[int] = None,
) -> FastAPI:
    repo = TimeSeriesRepository(sqlite_path=db_path)
    alert_engine = AlertEngine(repo=repo, cooldown_sec=alert_cooldown_sec)
    latest_event_state = {"version": 0}

    def notify_stream(_item: TelemetryOut) -> None:
        latest_event_state["version"] += 1

    mqtt_service = MQTTIngestionService(
        repo=repo,
        alert_engine=alert_engine,
        on_telemetry=notify_stream,
        enabled=mqtt_enabled,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        mqtt_service.start()
        yield
        mqtt_service.stop()
        repo.close()

    application = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        description=(
            "Layanan RESTful API (OpenAPI 3.1) untuk pipeline ingestion telemetri banjir, "
            "analitik laju kenaikan muka air, manajemen peringatan dini, dan kebijakan retensi data."
        ),
        lifespan=lifespan,
    )
    application.openapi_version = "3.1.0"

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.state.repo = repo
    application.state.alert_engine = alert_engine
    application.state.mqtt_service = mqtt_service

    @application.get("/health", tags=["Sistem"])
    def health_check() -> Dict[str, object]:
        return {
            "status": "ok",
            "service": "backend-api-banjir",
            "mqtt_connected": mqtt_service.connected,
            "influxdb_connected": repo.influxdb_connected,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @application.get("/", include_in_schema=False)
    def serve_dashboard():
        if DASHBOARD_PATH.exists():
            return FileResponse(str(DASHBOARD_PATH))
        return {"message": "Dashboard tidak ditemukan di /dashboard/index.html. Akses /docs untuk OpenAPI 3.1."}

    @application.post("/api/v1/auth/login", response_model=TokenResponse, tags=["Autentikasi"])
    def login(body: LoginRequest) -> TokenResponse:
        user = authenticate_user(body.username, body.password)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Username atau password salah",
            )
        token = create_access_token(user["username"], user["role"])
        return TokenResponse(
            access_token=token,
            expires_in_minutes=settings.jwt_expire_minutes,
            role=user["role"],
            username=user["username"],
        )

    @application.get("/api/v1/auth/me", response_model=UserProfile, tags=["Autentikasi"])
    def me(current_user: Dict[str, str] = Depends(get_current_user)) -> UserProfile:
        from .auth import USERS_DB

        profile = USERS_DB.get(current_user["username"], {})
        return UserProfile(
            username=current_user["username"],
            full_name=profile.get("full_name", current_user["username"]),
            role=current_user["role"],
        )

    @application.post(
        "/api/v1/telemetry/ingest",
        response_model=TelemetryOut,
        status_code=status.HTTP_201_CREATED,
        tags=["Telemetri"],
    )
    def ingest_telemetry(
        payload: TelemetryIn,
        _actor: Dict[str, str] = Depends(verify_ingest_auth),
    ) -> TelemetryOut:
        saved = repo.insert_telemetry(payload)
        alert_engine.evaluate(saved)
        notify_stream(saved)
        return saved

    @application.get("/api/v1/telemetry/latest", response_model=Optional[TelemetryOut], tags=["Telemetri"])
    def get_latest_telemetry(device_id: Optional[str] = Query(default=None)) -> Optional[TelemetryOut]:
        return repo.get_latest(device_id=device_id)

    @application.get("/api/v1/telemetry/history", response_model=List[TelemetryOut], tags=["Telemetri"])
    def get_telemetry_history(
        device_id: Optional[str] = Query(default=None),
        limit: int = Query(default=100, ge=1, le=2000),
        minutes: int = Query(default=60, ge=1, le=43200),
    ) -> List[TelemetryOut]:
        return repo.get_history(device_id=device_id, limit=limit, minutes=minutes)

    @application.get("/api/v1/analytics/summary", response_model=AnalyticsSummary, tags=["Analitik"])
    def get_analytics_summary(
        device_id: str = Query(default="esp32-unib-kel05-node01"),
        minutes: int = Query(default=60, ge=1, le=43200),
        bucket_minutes: int = Query(default=5, ge=1, le=1440),
    ) -> AnalyticsSummary:
        return repo.get_analytics(device_id=device_id, minutes=minutes, bucket_minutes=bucket_minutes)

    @application.get("/api/v1/alerts", response_model=List[AlertOut], tags=["Peringatan"])
    def list_alerts(
        limit: int = Query(default=50, ge=1, le=500),
        unacknowledged_only: bool = Query(default=False),
    ) -> List[AlertOut]:
        return repo.list_alerts(limit=limit, unacknowledged_only=unacknowledged_only)

    @application.post("/api/v1/alerts/{alert_id}/ack", response_model=AlertOut, tags=["Peringatan"])
    def ack_alert(
        alert_id: int,
        user: Dict[str, str] = Depends(require_roles("admin", "operator")),
    ) -> AlertOut:
        updated = repo.acknowledge_alert(alert_id=alert_id, username=user["username"])
        if updated is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert tidak ditemukan")
        return updated

    @application.post("/api/v1/devices/{device_id}/command", response_model=CommandAckOut, tags=["Kendali Perangkat"])
    def send_device_command(
        device_id: str,
        body: CommandIn,
        _user: Dict[str, str] = Depends(require_roles("admin", "operator")),
    ) -> CommandAckOut:
        payload = {"cmd": body.cmd, "value": body.value}
        dispatched = mqtt_service.publish_command(device_id, payload)
        return CommandAckOut(
            device_id=device_id,
            cmd=body.cmd,
            value=body.value,
            dispatched_via="mqtt" if dispatched else "queued_local",
            topic=f"unib/iot/kel05/banjir/{device_id}/command",
            sent_at=datetime.now(timezone.utc).isoformat(),
        )

    @application.get("/api/v1/storage/retention", response_model=RetentionPolicyOut, tags=["Penyimpanan & Retensi"])
    def get_retention_policy() -> RetentionPolicyOut:
        return repo.get_retention_stats()

    @application.post("/api/v1/storage/retention/apply", response_model=RetentionApplyOut, tags=["Penyimpanan & Retensi"])
    def apply_retention_policy(
        raw_days: Optional[int] = Query(default=None, ge=0, le=3650),
        agg_days: Optional[int] = Query(default=None, ge=1, le=3650),
        _user: Dict[str, str] = Depends(require_roles("admin")),
    ) -> RetentionApplyOut:
        return repo.apply_retention_and_aggregation(raw_days=raw_days, agg_days=agg_days)

    @application.get("/api/v1/stream", tags=["Telemetri"])
    async def stream_telemetry():
        async def event_generator():
            last_ver = -1
            while True:
                curr_ver = latest_event_state["version"]
                if curr_ver != last_ver:
                    latest = repo.get_latest()
                    if latest is not None:
                        yield f"data: {latest.model_dump_json()}\n\n"
                    last_ver = curr_ver
                await asyncio.sleep(0.5)

        return StreamingResponse(event_generator(), media_type="text/event-stream")

    return application


app = create_app()

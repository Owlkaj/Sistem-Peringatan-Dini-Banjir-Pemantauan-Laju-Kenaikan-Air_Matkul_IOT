from fastapi import FastAPI, WebSocket, WebSocketDisconnect, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import Literal
import statistics

app = FastAPI(title="IoT Lab-3 HTTP & WebSocket Server", version="1.0.0")

# Penyimpanan memori sementara (In-memory storage)
telemetry_history = []
device_sockets = {}
device_state = {"esp32-bengkulu-01": "OFF"}

class TelemetryPayload(BaseModel):
    node_id: str = Field(..., min_length=3, max_length=40)
    seq: int = Field(..., ge=0)
    temp_c: float = Field(..., ge=-40.0, le=85.0)
    hum_pct: float = Field(..., ge=0.0, le=100.0)
    water_level_cm: float = Field(..., ge=0.0, le=500.0)
    pump_state: Literal["ON", "OFF"] = "OFF"

async def broadcast_dashboards(message: dict):
    # Mengirim broadcast ke semua dashboard/klien yang terhubung
    pass

@app.post("/api/v1/telemetry", status_code=201)
async def ingest_telemetry_http(payload: TelemetryPayload):
    record = payload.model_dump()
    record["transport"] = "HTTP_POST"
    record["alert"] = payload.water_level_cm >= 150.0
    
    telemetry_history.append(record)
    
    # Logika Auto-Flood Guard (C6)
    if payload.water_level_cm >= 150.0:
        device_state[payload.node_id] = "ON"
        if payload.node_id in device_sockets:
            try:
                await device_sockets[payload.node_id].send_json({
                    "type": "ACTUATOR_CMD",
                    "pump_state": "ON",
                    "source": "AUTO_FLOOD_GUARD"
                })
            except Exception:
                pass
    
    return {
        "status": "accepted", 
        "desired_pump_state": device_state.get(payload.node_id, "OFF")
    }

@app.get("/api/v1/stats")
async def get_telemetry_stats():
    if not telemetry_history:
        return {"count": 0, "avg_water_level": 0.0, "min_water_level": 0.0, "max_water_level": 0.0}
    
    recent_water = [r["water_level_cm"] for r in telemetry_history[-50:]]
    return {
        "count": len(recent_water),
        "avg_water_level": round(statistics.mean(recent_water), 2),
        "min_water_level": min(recent_water),
        "max_water_level": max(recent_water)
    }

@app.websocket("/ws/device/{node_id}")
async def websocket_device(websocket: WebSocket, node_id: str):
    await websocket.accept()
    device_sockets[node_id] = websocket
    try:
        while True:
            msg = await websocket.receive_json()
            telemetry_history.append(msg)
    except WebSocketDisconnect:
        device_sockets.pop(node_id, None)

@app.get("/", response_class=HTMLResponse)
async def dashboard_home():
    return """
    <html>
        <head><title>IoT Lab-3 Dashboard</title></head>
        <body style="font-family: Arial; padding: 20px;">
            <h2>🚀 FastAPI IoT Dashboard (Lab-3)</h2>
            <p>Server Aktif! Buka <a href="/docs" target="_blank">/docs (Swagger UI)</a> untuk menguji endpoint REST API.</p>
        </body>
    </html>
    """
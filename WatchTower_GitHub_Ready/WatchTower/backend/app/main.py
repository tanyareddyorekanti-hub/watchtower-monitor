import asyncio
from contextlib import asynccontextmanager
import json
import hmac
import logging
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .alerts import evaluate_rules, seed_alerts
from .config import settings
from .database import database, init_db
from .schemas import AlertIn, AlertPatch, EventIn

logger = logging.getLogger("watchtower")

async def periodic_alert_check() -> None:
    """Re-evaluate windows even during quiet periods so expired incidents resolve."""
    while True:
        await asyncio.sleep(10)
        try:
            changes = evaluate_rules()
            for change in changes:
                await manager.broadcast({"type": "alert", "data": change})
            await manager.broadcast({"type": "metrics", "data": build_overview("1h")})
        except Exception:
            logger.exception("Periodic alert evaluation failed; it will retry on the next interval")


def validate_production_secrets() -> None:
    if settings.environment != "production":
        return
    ingestion_key = settings.api_key or ""
    dashboard_key = settings.dashboard_token or ""
    placeholders = {"wt_demo_ingest_key_change_me", "replace-with-a-long-random-ingestion-key"}
    if len(ingestion_key) < 32 or ingestion_key in placeholders or "replace" in ingestion_key.lower():
        raise RuntimeError("Production requires a unique WATCHTOWER_API_KEY of at least 32 characters")
    if len(dashboard_key) < 32 or "replace" in dashboard_key.lower():
        raise RuntimeError("Production requires a unique WATCHTOWER_DASHBOARD_TOKEN of at least 32 characters")
    if hmac.compare_digest(ingestion_key.encode("utf-8"), dashboard_key.encode("utf-8")):
        raise RuntimeError("Production ingestion and dashboard tokens must be different")


@asynccontextmanager
async def lifespan(application: FastAPI):
    validate_production_secrets()
    init_db()
    seed_alerts()
    cutoff = (utcnow() - timedelta(days=max(1, settings.retention_days))).isoformat()
    with database() as db:
        db.execute("DELETE FROM events WHERE occurred_at < ?", (cutoff,))
    task = asyncio.create_task(periodic_alert_check())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="WatchTower API",
    description="Real-time application observability: events, metrics, services and alerting.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "X-Dashboard-Token"],
)


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        async with self.lock:
            self.connections.add(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self.lock:
            self.connections.discard(ws)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        message = json.dumps(payload, default=str)
        async with self.lock:
            peers = list(self.connections)
        if not peers:
            return
        results = await asyncio.gather(*(peer.send_text(message) for peer in peers), return_exceptions=True)
        stale = [peer for peer, result in zip(peers, results) if isinstance(result, Exception)]
        if stale:
            async with self.lock:
                for peer in stale:
                    self.connections.discard(peer)


manager = ConnectionManager()


def dashboard_access(x_dashboard_token: str | None = Header(default=None)) -> None:
    if settings.dashboard_token and not hmac.compare_digest((x_dashboard_token or "").encode("utf-8"), settings.dashboard_token.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Dashboard authentication required")


def ingest_access(x_api_key: str | None = Header(default=None)) -> None:
    if not settings.api_key or not hmac.compare_digest((x_api_key or "").encode("utf-8"), settings.api_key.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid ingestion API key")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime | None) -> str:
    return (value or utcnow()).astimezone(timezone.utc).isoformat()


def event_dict(row) -> dict:
    item = dict(row)
    item["metadata"] = json.loads(item.get("metadata") or "{}")
    return item


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    rank = max(0, math.ceil(p * len(values)) - 1)
    return round(values[rank], 2)


def build_overview(range_name: str) -> dict:
    minutes = {"15m": 15, "1h": 60, "6h": 360, "24h": 1440}[range_name]
    now = utcnow()
    start = now - timedelta(minutes=minutes)
    with database() as db:
        rows = db.execute(
            "SELECT occurred_at, service, level, duration_ms, status_code FROM events WHERE occurred_at >= ? ORDER BY occurred_at ASC",
            (start.isoformat(),),
        ).fetchall()
        open_alerts = db.execute("SELECT COUNT(*) AS c FROM alert_incidents WHERE status = 'firing'").fetchone()["c"]
        active_services = db.execute("SELECT COUNT(DISTINCT service) AS c FROM events WHERE occurred_at >= ?", ((now - timedelta(minutes=5)).isoformat(),)).fetchone()["c"]
    total = len(rows)
    error_count = sum(1 for row in rows if row["level"] in ("error", "critical") or (row["status_code"] or 0) >= 500)
    durations = [float(row["duration_ms"]) for row in rows if row["duration_ms"] is not None]
    avg = round(sum(durations) / len(durations), 2) if durations else 0.0
    rpm = round(total / minutes, 2)
    bucket_minutes = 1 if minutes <= 60 else (5 if minutes <= 360 else 30)
    bucket_size = bucket_minutes * 60
    bucket_map: dict[int, dict] = {}
    first_bucket = int(start.timestamp() // bucket_size * bucket_size)
    last_bucket = int(now.timestamp() // bucket_size * bucket_size)
    for stamp in range(first_bucket, last_bucket + bucket_size, bucket_size):
        bucket_map[stamp] = {"time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(), "events": 0, "errors": 0, "avg_latency": 0.0, "_latencies": []}
    for row in rows:
        try:
            stamp = int(datetime.fromisoformat(row["occurred_at"]).timestamp() // bucket_size * bucket_size)
        except ValueError:
            continue
        if stamp not in bucket_map:
            continue
        point = bucket_map[stamp]
        point["events"] += 1
        if row["level"] in ("error", "critical") or (row["status_code"] or 0) >= 500:
            point["errors"] += 1
        if row["duration_ms"] is not None:
            point["_latencies"].append(float(row["duration_ms"]))
    timeline = []
    for point in bucket_map.values():
        latency = point.pop("_latencies")
        point["avg_latency"] = round(sum(latency) / len(latency), 1) if latency else 0
        timeline.append(point)
    return {
        "range": range_name,
        "generated_at": now.isoformat(),
        "total_events": total,
        "events_per_minute": rpm,
        "error_count": error_count,
        "error_rate": round(error_count / total * 100, 2) if total else 0,
        "avg_latency_ms": avg,
        "p95_latency_ms": percentile(durations, 0.95),
        "active_alerts": int(open_alerts),
        "active_services": int(active_services),
        "timeline": timeline,
    }


@app.get("/healthz")
def healthz() -> dict:
    with database() as db:
        db.execute("SELECT 1").fetchone()
    return {"status": "ok", "service": "watchtower-api", "time": utcnow().isoformat()}


@app.get("/api/v1/config")
def public_config() -> dict:
    return {"dashboard_auth_required": bool(settings.dashboard_token), "test_event_enabled": settings.environment != "production", "version": app.version, "demo_mode": settings.environment != "production"}


@app.post("/api/v1/events", status_code=202, dependencies=[Depends(ingest_access)])
async def ingest_event(payload: EventIn) -> dict:
    return await _store_events([payload])


@app.post("/api/v1/events/bulk", status_code=202, dependencies=[Depends(ingest_access)])
async def ingest_bulk(payload: list[EventIn]) -> dict:
    if not payload or len(payload) > 100:
        raise HTTPException(status_code=422, detail="Batch must contain between 1 and 100 events")
    return await _store_events(payload)


async def _store_events(payloads: list[EventIn]) -> dict:
    if not payloads or len(payloads) > 100:
        raise HTTPException(status_code=422, detail="Batch must contain between 1 and 100 events")
    received = utcnow().isoformat()
    inserted = []
    with database() as db:
        for payload in payloads:
            occurred = iso(payload.timestamp)
            cur = db.execute("""INSERT INTO events
                (occurred_at, received_at, service, environment, level, message, trace_id, duration_ms, status_code, method, path, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (occurred, received, payload.service, payload.environment, payload.level, payload.message,
                 payload.trace_id, payload.duration_ms, payload.status_code, payload.method, payload.path,
                 json.dumps(payload.metadata, separators=(",", ":"), default=str)))
            inserted.append({"id": cur.lastrowid, "occurred_at": occurred, "received_at": received,
                             "service": payload.service, "environment": payload.environment, "level": payload.level,
                             "message": payload.message, "trace_id": payload.trace_id, "duration_ms": payload.duration_ms,
                             "status_code": payload.status_code, "method": payload.method, "path": payload.path,
                             "metadata": payload.metadata})
    alerts = evaluate_rules()
    for event in inserted:
        await manager.broadcast({"type": "event", "data": event})
    for alert in alerts:
        await manager.broadcast({"type": "alert", "data": alert})
    await manager.broadcast({"type": "metrics", "data": build_overview("1h")})
    return {"accepted": len(inserted), "event_ids": [item["id"] for item in inserted], "alerts_emitted": len(alerts)}


@app.post("/api/v1/demo/test-event", status_code=202, dependencies=[Depends(dashboard_access)])
async def demo_test_event() -> dict:
    if settings.environment == "production":
        raise HTTPException(status_code=404, detail="Not found")
    payload = EventIn(service="watchtower-demo", environment="development", level="info",
                      message="Manual test event received from dashboard", duration_ms=86.0,
                      status_code=200, method="GET", path="/demo/test-event",
                      metadata={"source": "dashboard-test-button"})
    return await _store_events([payload])


@app.get("/api/v1/overview", dependencies=[Depends(dashboard_access)])
def overview(range: str = Query(default="1h", pattern="^(15m|1h|6h|24h)$")) -> dict:
    return build_overview(range)


@app.get("/api/v1/logs", dependencies=[Depends(dashboard_access)])
def logs(
    level: str | None = None,
    service: str | None = None,
    q: str | None = Query(default=None, max_length=200),
    environment: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: int | None = Query(default=None, ge=1),
) -> dict:
    clauses: list[str] = []
    params: list[Any] = []
    if level and level != "all":
        if level not in ("debug", "info", "warning", "error", "critical"):
            raise HTTPException(status_code=422, detail="Invalid log level")
        clauses.append("level = ?"); params.append(level)
    if service and service != "all":
        clauses.append("service = ?"); params.append(service)
    if environment and environment != "all":
        clauses.append("environment = ?"); params.append(environment)
    if q:
        clauses.append("(message LIKE ? OR trace_id LIKE ? OR path LIKE ?)")
        params.extend([f"%{q}%"] * 3)
    if cursor:
        clauses.append("id < ?"); params.append(cursor)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with database() as db:
        total = db.execute("SELECT COUNT(*) AS c FROM events" + where, params).fetchone()["c"]
        rows = db.execute("SELECT * FROM events" + where + " ORDER BY id DESC LIMIT ?", (*params, limit + 1)).fetchall()
    has_more = len(rows) > limit
    items = [event_dict(row) for row in rows[:limit]]
    return {"items": items, "total": int(total), "has_more": has_more,
            "next_cursor": items[-1]["id"] if has_more and items else None}


@app.get("/api/v1/services", dependencies=[Depends(dashboard_access)])
def services() -> dict:
    since = (utcnow() - timedelta(hours=24)).isoformat()
    with database() as db:
        rows = db.execute("""SELECT service, environment, COUNT(*) AS events,
            SUM(CASE WHEN level IN ('error','critical') OR status_code >= 500 THEN 1 ELSE 0 END) AS errors,
            AVG(duration_ms) AS avg_latency, MAX(occurred_at) AS last_seen
            FROM events WHERE occurred_at >= ? GROUP BY service, environment ORDER BY service""", (since,)).fetchall()
    items = []
    for row in rows:
        errors = int(row["errors"] or 0); count = int(row["events"] or 0)
        rate = (errors / count * 100) if count else 0
        items.append({"service": row["service"], "environment": row["environment"], "events_24h": count,
                      "errors_24h": errors, "error_rate": round(rate, 2),
                      "avg_latency_ms": round(float(row["avg_latency"] or 0), 2),
                      "last_seen": row["last_seen"], "status": "critical" if rate >= 10 else ("degraded" if rate >= 2 else "healthy")})
    return {"items": items}


@app.get("/api/v1/alerts", dependencies=[Depends(dashboard_access)])
def get_alerts() -> dict:
    with database() as db:
        rules = db.execute("SELECT * FROM alert_rules ORDER BY created_at DESC").fetchall()
        incidents = db.execute("SELECT * FROM alert_incidents ORDER BY started_at DESC LIMIT 100").fetchall()
    return {"rules": [dict(row) | {"enabled": bool(row["enabled"])} for row in rules], "incidents": [dict(row) for row in incidents]}


@app.post("/api/v1/alerts", status_code=201, dependencies=[Depends(dashboard_access)])
async def create_alert(payload: AlertIn) -> dict:
    rule_id = str(uuid.uuid4())
    with database() as db:
        db.execute("""INSERT INTO alert_rules (id, name, metric, threshold, window_minutes, severity, enabled, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (rule_id, payload.name, payload.metric, payload.threshold,
            payload.window_minutes, payload.severity, int(payload.enabled), utcnow().isoformat()))
        row = db.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
    result = dict(row) | {"enabled": bool(row["enabled"])}
    await manager.broadcast({"type": "rule", "data": result})
    return result


@app.patch("/api/v1/alerts/{rule_id}", dependencies=[Depends(dashboard_access)])
async def patch_alert(rule_id: str, payload: AlertPatch) -> dict:
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="No changes supplied")
    resolved = []
    with database() as db:
        exists = db.execute("SELECT id FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Alert rule not found")
        for key, value in data.items():
            db.execute(f"UPDATE alert_rules SET {key} = ? WHERE id = ?", (int(value) if key == "enabled" else value, rule_id))
        if data.get("enabled") is False:
            now = utcnow().isoformat()
            open_rows = db.execute("SELECT * FROM alert_incidents WHERE rule_id = ? AND status = 'firing'", (rule_id,)).fetchall()
            db.execute("UPDATE alert_incidents SET status = 'resolved', resolved_at = ? WHERE rule_id = ? AND status = 'firing'", (now, rule_id))
            for incident in open_rows:
                resolved.append(dict(incident) | {"status": "resolved", "resolved_at": now})
        row = db.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)).fetchone()
    result = dict(row) | {"enabled": bool(row["enabled"])}
    await manager.broadcast({"type": "rule", "data": result})
    for incident in resolved:
        await manager.broadcast({"type": "alert", "data": incident})
    return result


@app.delete("/api/v1/alerts/{rule_id}", status_code=204, dependencies=[Depends(dashboard_access)])
def delete_alert(rule_id: str) -> None:
    with database() as db:
        cur = db.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Alert rule not found")


@app.websocket("/api/v1/stream")
async def event_stream(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token", "")
    if settings.dashboard_token and not hmac.compare_digest(token.encode("utf-8"), settings.dashboard_token.encode("utf-8")):
        await websocket.close(code=1008)
        return
    await manager.connect(websocket)
    try:
        await websocket.send_text(json.dumps({"type": "connected", "data": {"time": utcnow().isoformat()}}))
        while True:
            # Client ping frames keep intermediaries from considering the connection idle.
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception:
        await manager.disconnect(websocket)

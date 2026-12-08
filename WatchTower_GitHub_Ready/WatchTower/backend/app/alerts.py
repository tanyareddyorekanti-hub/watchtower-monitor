import uuid
import math
from datetime import datetime, timedelta, timezone
from .database import database


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values.sort()
    idx = max(0, min(len(values) - 1, math.ceil(pct * len(values)) - 1))
    return float(values[idx])


def evaluate_rules(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    emitted: list[dict] = []
    with database() as db:
        rules = db.execute("SELECT * FROM alert_rules WHERE enabled = 1").fetchall()
        for rule in rules:
            since = (now - timedelta(minutes=rule["window_minutes"])).isoformat()
            rows = db.execute(
                "SELECT level, status_code, duration_ms FROM events WHERE occurred_at >= ? ORDER BY occurred_at DESC LIMIT 20000",
                (since,),
            ).fetchall()
            count = len(rows)
            if rule["metric"] == "error_rate":
                value = (sum(1 for r in rows if r["level"] in ("error", "critical") or (r["status_code"] or 0) >= 500) / count * 100) if count else 0.0
            elif rule["metric"] == "error_count":
                value = float(sum(1 for r in rows if r["level"] in ("error", "critical") or (r["status_code"] or 0) >= 500))
            else:
                value = _percentile([float(r["duration_ms"]) for r in rows if r["duration_ms"] is not None], 0.95)
            firing = value > float(rule["threshold"])
            open_incident = db.execute(
                "SELECT * FROM alert_incidents WHERE rule_id = ? AND status = 'firing' ORDER BY started_at DESC LIMIT 1",
                (rule["id"],),
            ).fetchone()
            if firing and not open_incident:
                incident = {
                    "id": str(uuid.uuid4()), "rule_id": rule["id"], "rule_name": rule["name"],
                    "severity": rule["severity"], "metric": rule["metric"], "observed_value": round(value, 2),
                    "threshold": float(rule["threshold"]), "status": "firing", "started_at": now.isoformat(),
                    "resolved_at": None,
                }
                db.execute("""INSERT INTO alert_incidents
                    (id, rule_id, rule_name, severity, metric, observed_value, threshold, status, started_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'firing', ?)""",
                    (incident["id"], incident["rule_id"], incident["rule_name"], incident["severity"],
                     incident["metric"], incident["observed_value"], incident["threshold"], incident["started_at"]))
                emitted.append(incident)
            elif firing and open_incident:
                db.execute("UPDATE alert_incidents SET observed_value = ? WHERE id = ?", (round(value, 2), open_incident["id"]))
            elif not firing and open_incident:
                db.execute("UPDATE alert_incidents SET status = 'resolved', resolved_at = ? WHERE id = ?", (now.isoformat(), open_incident["id"]))
                emitted.append({"id": open_incident["id"], "rule_id": rule["id"], "rule_name": rule["name"],
                                "severity": rule["severity"], "metric": rule["metric"], "observed_value": round(value, 2),
                                "threshold": float(rule["threshold"]), "status": "resolved", "started_at": open_incident["started_at"],
                                "resolved_at": now.isoformat()})
    return emitted


def seed_alerts() -> None:
    defaults = [
        ("seed-error-rate", "Elevated error rate", "error_rate", 5.0, 5, "critical"),
        ("seed-p95-latency", "High p95 latency", "latency_p95", 900.0, 5, "warning"),
        ("seed-error-count", "Error burst", "error_count", 12.0, 5, "warning"),
    ]
    now = datetime.now(timezone.utc).isoformat()
    with database() as db:
        existing = db.execute("SELECT COUNT(*) AS count FROM alert_rules").fetchone()["count"]
        if existing:
            return
        for item in defaults:
            db.execute("""INSERT OR IGNORE INTO alert_rules
                (id, name, metric, threshold, window_minutes, severity, enabled, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)""", (*item, now))

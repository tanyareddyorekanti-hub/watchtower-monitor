"""Generate realistic demo telemetry for a fresh WatchTower install."""
import os
import random
import time
import uuid
from datetime import datetime, timezone

import httpx

API_URL = os.getenv("WATCHTOWER_API_URL", "http://127.0.0.1:8000").rstrip("/")
API_KEY = os.getenv("WATCHTOWER_API_KEY", "wt_demo_ingest_key_change_me")
DEMO_ENABLED = os.getenv("WATCHTOWER_DEMO_TRAFFIC", "true").lower() in ("1", "true", "yes")

SERVICES = {
    "checkout-api": ["/api/checkout", "/api/orders", "/api/payment/confirm"],
    "identity-service": ["/api/login", "/api/session/refresh", "/api/users/me"],
    "catalog-service": ["/api/products", "/api/categories", "/api/search"],
    "notification-worker": ["/jobs/email", "/jobs/push", "/jobs/digest"],
}


def create_event() -> dict:
    service = random.choice(list(SERVICES))
    spike = int(time.time()) % 150 < 16
    failure_chance = 0.23 if spike else 0.025
    slow_chance = 0.35 if spike else 0.06
    failed = random.random() < failure_chance
    slow = random.random() < slow_chance
    duration = random.uniform(1100, 2600) if slow else random.lognormvariate(5.1, 0.48)
    level = "error" if failed else ("warning" if slow else "info")
    status = random.choice([500, 502, 503]) if failed else (201 if service == "checkout-api" else 200)
    path = random.choice(SERVICES[service])
    messages = {
        "error": random.choice(["Upstream dependency returned an error", "Request failed after retry budget exhausted", "Database transaction rolled back"]),
        "warning": random.choice(["Request latency exceeded service target", "Connection pool nearing capacity", "Retrying transient dependency failure"]),
        "info": random.choice(["Request completed successfully", "Cache lookup completed", "Background task processed"]),
    }
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": service,
        "environment": "production",
        "level": level,
        "message": messages[level],
        "trace_id": uuid.uuid4().hex[:16],
        "duration_ms": round(duration, 2),
        "status_code": status,
        "method": random.choice(["GET", "GET", "POST"]),
        "path": path,
        "metadata": {"region": "ap-south-1", "instance": f"{service}-{random.randint(1, 4)}", "demo": True},
    }


def main() -> None:
    if not DEMO_ENABLED:
        print("WatchTower demo traffic is disabled.", flush=True)
        while True:
            time.sleep(3600)
    headers = {"X-API-Key": API_KEY}
    with httpx.Client(timeout=8) as client:
        while True:
            try:
                response = client.post(f"{API_URL}/api/v1/events", json=create_event(), headers=headers)
                response.raise_for_status()
            except Exception as exc:
                print(f"Waiting for WatchTower API: {exc}", flush=True)
                time.sleep(2)
                continue
            time.sleep(random.uniform(0.65, 1.4))


if __name__ == "__main__":
    main()

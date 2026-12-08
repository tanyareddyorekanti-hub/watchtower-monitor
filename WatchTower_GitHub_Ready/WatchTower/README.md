# WatchTower

**Real-Time Application Monitoring Dashboard** — collect application telemetry, inspect structured logs, watch latency and error rates update live, and trigger threshold-based alerts when a service degrades.

![WatchTower](docs/dashboard-preview.svg)

WatchTower is a self-hostable observability starter built around a small FastAPI ingestion service, SQLite event storage, WebSocket updates, a React dashboard, and a demo traffic generator. It is designed to be easy to run locally and straightforward to extend.

## What works

- **Live event ingestion:** authenticated single-event and batch ingestion endpoints, schema validation, trace IDs, structured metadata, status codes and request durations.
- **Operational dashboard:** events/minute, total volume, error rate, average and p95 latency, active alerts, throughput timeline and service health.
- **Log explorer:** live log feed, level/service/search filters, pagination-ready API response, and an event detail panel with metadata JSON.
- **Service discovery:** services are created from their first event; health is summarized from recent error ratios, traffic and latency.
- **Alert rules:** create, pause/resume and delete rules for error rate, p95 latency and error count. Incidents are recorded as firing/resolved and streamed to connected dashboards.
- **Real-time transport:** WebSocket stream delivers new events, metrics and incident changes without requiring a page refresh.
- **Instrumentation SDK:** lightweight Python client and ASGI middleware to capture HTTP method, path, response status and elapsed time without collecting request bodies.
- **Demo traffic:** optional simulator emits realistic service events, warning/error bursts and slow requests so the dashboard has activity immediately.
- **Deployment tooling:** Docker Compose, persistent data volume, health checks, Nginx reverse proxy, CI workflow, and automated API tests.

## Quick start (recommended)

Requirements: Docker Engine and the Docker Compose plugin.

```bash
git clone https://github.com/<your-username>/watchtower.git
cd watchtower
cp .env.example .env
```

Edit `.env` and replace `WATCHTOWER_API_KEY` with a long random value. To protect dashboard reads as well, set `WATCHTOWER_DASHBOARD_TOKEN` to a separate long random value. Production mode refuses to start with placeholder, short or identical ingestion/dashboard tokens. Then start the app and demo traffic:

```bash
docker compose --profile demo up --build -d
```

Open **http://localhost:8080**. The simulator starts after the API is healthy and sends telemetry automatically. You should see traffic, discovered services and occasional alert incidents. To stop the stack:

```bash
docker compose down
```

Telemetry is stored in the named `watchtower-data` volume and remains after normal container restarts. To delete the database as well, run `docker compose down -v` (destructive).

### Run without generated demo traffic

```bash
docker compose up --build -d
```

The dashboard starts without a simulator. Your applications can send events using the ingestion API. Alternatively, the dashboard's **Send test event** button adds one local demo event when `WATCHTOWER_ENVIRONMENT` is not `production`.

### Configuration

| Variable | Default | Description |
|---|---|---|
| `WATCHTOWER_ENVIRONMENT` | `demo` | Set to `production` to disable the dashboard test-event endpoint. |
| `WATCHTOWER_PORT` | `8080` | Host port for the dashboard and proxied API. |
| `WATCHTOWER_API_KEY` | demo key | Required `X-API-Key` for event ingestion. Replace before sharing/deploying. |
| `WATCHTOWER_DASHBOARD_TOKEN` | empty | Optional token required for dashboard API reads and WebSocket stream. |
| `WATCHTOWER_ALLOWED_ORIGINS` | localhost origins | Comma-separated CORS origins for direct API development. |
| `WATCHTOWER_RETENTION_DAYS` | `14` | Event retention window; expired events are removed at API startup. |
| `WATCHTOWER_DEMO_TRAFFIC` | `true` | Enable or disable generated traffic in the demo simulator. |

The app reads these values from the environment (and `.env` when running natively). Keep `.env` private; it is git-ignored.

## Send an event

Single event:

```bash
curl -X POST http://localhost:8080/api/v1/events \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: YOUR_WATCHTOWER_API_KEY' \
  -d '{
    "service": "checkout-api",
    "environment": "production",
    "level": "info",
    "message": "Checkout completed",
    "trace_id": "tr_01HX8P2N7Q",
    "duration_ms": 142.7,
    "status_code": 200,
    "method": "POST",
    "path": "/api/checkout",
    "metadata": {"region": "ap-south-1", "release": "2026.12.1"}
  }'
```

Batch event ingestion (1–100 items per request):

```bash
curl -X POST http://localhost:8080/api/v1/events/bulk \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: YOUR_WATCHTOWER_API_KEY' \
  -d '[{"service":"catalog-api","level":"warning","message":"Cache miss","duration_ms":235}]'
```

Timestamps are optional and default to server receive time. Naive timestamps are interpreted as UTC. Valid levels are `debug`, `info`, `warning`, `error` and `critical`. Event message size is limited to 4,000 characters; duration is limited to 600,000 ms.

## Python instrumentation SDK

The small SDK is in `sdk/python/watchtower.py`. It uses only the Python standard library and sends events on a background thread so telemetry delivery does not block the request handler. A runnable instrumented example is included in `examples/fastapi_app/` (see its README for setup and test routes).

```python
from fastapi import FastAPI
from watchtower import WatchTowerClient, WatchTowerMiddleware

app = FastAPI()
client = WatchTowerClient(
    endpoint="http://localhost:8080",
    api_key="YOUR_WATCHTOWER_API_KEY",
    service="orders-api",
    environment="production",
)
app.add_middleware(WatchTowerMiddleware, client=client)

@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    return {"order_id": order_id}
```

Run the application with `PYTHONPATH=/path/to/watchtower/sdk/python` or copy the SDK module into your service. The middleware intentionally excludes `/healthz` by default, does not read request/response bodies, and re-raises application exceptions after recording a sanitized exception-type event. Call `client.close()` during your app's shutdown lifecycle for a graceful final flush. For high-throughput production use, prefer a dedicated telemetry agent/collector and tune queue/batching to your workload.

## API reference

FastAPI's interactive OpenAPI page is available at **http://localhost:8080/docs** and the schema at `/openapi.json`.

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/healthz` | Liveness and database check |
| `GET` | `/api/v1/config` | Public dashboard auth configuration |
| `POST` | `/api/v1/events` | Ingest one event (`X-API-Key`) |
| `POST` | `/api/v1/events/bulk` | Ingest 1–100 events (`X-API-Key`) |
| `GET` | `/api/v1/overview?range=1h` | Dashboard metric summary (`15m`, `1h`, `6h`, `24h`) |
| `GET` | `/api/v1/logs` | Query logs (`level`, `service`, `environment`, `q`, `limit`, `cursor`) |
| `GET` | `/api/v1/services` | Service inventory and health |
| `GET` | `/api/v1/alerts` | Alert rules and recent incidents |
| `POST` | `/api/v1/alerts` | Create an alert rule |
| `PATCH` | `/api/v1/alerts/{id}` | Update rule fields, including `enabled` |
| `DELETE` | `/api/v1/alerts/{id}` | Delete a rule |
| `WS` | `/api/v1/stream` | Live events, metrics and alert messages |
| `POST` | `/api/v1/demo/test-event` | Generate a local test event (non-production only) |

Dashboard read endpoints and WebSocket access are open by default for local development. Set `WATCHTOWER_DASHBOARD_TOKEN` to require `X-Dashboard-Token` on REST reads and `?token=` on the WebSocket connection. Ingestion always requires `X-API-Key`.

## Run locally without Docker

Use Python 3.12+ and Node.js 20+.

Terminal 1 — API:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
set WATCHTOWER_DATABASE_PATH=./watchtower.db  # Windows cmd
# export WATCHTOWER_DATABASE_PATH=./watchtower.db  # macOS/Linux
uvicorn app.main:app --reload --port 8000
```

Terminal 2 — frontend:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` and WebSocket requests to `localhost:8000`. To generate demo data natively, run `python -m app.simulator` from `backend` in a third terminal with `WATCHTOWER_API_URL=http://localhost:8000` and the matching API key.

## Tests and CI

```bash
cd backend
pip install -r requirements.txt pytest
PYTHONPATH=. pytest -q
```

The GitHub Actions workflow runs the API test suite and frontend production build on pushes and pull requests to `main`/`master`. Tests cover ingestion authentication, event/batch validation, metrics, filtering, service discovery, alert CRUD/evaluation, dashboard token protection, demo event handling and WebSocket delivery.

## Architecture

```text
Application / Python SDK / Demo simulator
                 |
                 | POST /api/v1/events (+ X-API-Key)
                 v
          FastAPI ingestion API
                 |
         +-------+--------+
         |                |
      SQLite         Alert evaluator
         |                |
         +-------+--------+
                 |
       WebSocket broadcast hub
                 |
          Nginx reverse proxy
                 |
        React monitoring console
```

SQLite is intentionally used to keep the project self-contained. It is appropriate for a single-node demo and small internal deployment. For a high-volume multi-node deployment, move event storage to PostgreSQL/ClickHouse, add a durable queue (Kafka, NATS or Redis Streams), run alert evaluation as a worker, and add multi-tenant identity/authorization.

## Security and production-readiness

This repository is a functional, self-hostable project and portfolio foundation. It is **not a drop-in replacement for a hardened commercial observability platform**. Before exposing it publicly:

1. Use TLS at the edge; set strong, distinct ingestion and dashboard tokens through secrets management.
2. Add real user authentication, RBAC, tenant scoping, audit logs and per-key rate limits. The optional dashboard token is a shared access gate, not a user identity system.
3. Restrict network access to ingestion and dashboard routes; never expose the SQLite file or database volume.
4. Review metadata and message contents for secrets/PII; apply scrubbing before ingestion and define retention policies.
5. For large-scale ingestion, replace SQLite and in-process WebSocket fan-out with a production database, durable message broker and horizontally scalable stream layer.
6. Add external notification integrations (email, Slack, PagerDuty, etc.) before relying on alert rules for on-call response. Current alerts create dashboard incidents and live notifications only.

See [SECURITY.md](SECURITY.md) for the threat model and deployment checklist.

## License

MIT — see [LICENSE](LICENSE).

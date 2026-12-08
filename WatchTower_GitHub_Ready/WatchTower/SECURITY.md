# Security policy

## Supported use

WatchTower is intended for local development, demos, learning, and controlled internal evaluation. It accepts operational telemetry that may contain sensitive application details. Treat the service as a sensitive internal system.

## Current safeguards

- Ingestion requires an API key and validates structured fields with Pydantic.
- Dashboard read APIs can be gated with a shared dashboard token.
- The WebSocket stream applies the same optional dashboard token gate.
- Request bodies are not collected by the included Python ASGI middleware.
- Event field sizes, duration ranges and batch sizes are bounded.
- Production startup refuses placeholder/short keys and requires distinct ingestion and dashboard tokens.
- The API runs as a non-root user in the supplied container image.
- The backend binds to the internal Compose network by default; Nginx is the exposed web entry point.
- Event retention is bounded by the configured number of days and cleaned at startup.

## Known limitations

- The dashboard token is a shared bearer token, not individual identity, RBAC or tenant isolation.
- REST reads and the stream are unauthenticated by default for local demo convenience. Configure `WATCHTOWER_DASHBOARD_TOKEN` before sharing access.
- WebSocket token authentication uses a query parameter because browser WebSocket APIs do not support custom request headers. Use TLS and avoid logging full query strings at the reverse proxy.
- SQLite and in-process WebSocket fan-out are single-node components, not a horizontal scale-out design.
- There is no external paging/notification integration, anomaly detection, tamper-resistant audit log, or per-key rate limiting in this version.
- Message and metadata content is provided by the monitored application. Do not send credentials, access tokens, customer secrets, payment details or unnecessary personal data.
- The API key and dashboard token must be rotated and supplied from a secrets manager for production.

## Responsible deployment checklist

- [ ] Replace the demo ingestion key and set a distinct dashboard token.
- [ ] Put the service behind HTTPS/TLS and restrict network access.
- [ ] Add individual authentication, authorization, tenant isolation and audit logging.
- [ ] Add request rate limits, quotas, event-size limits at the edge and abuse monitoring.
- [ ] Scrub secrets/PII before ingestion; define retention and deletion policies.
- [ ] Back up and protect the database volume; test restore procedures.
- [ ] Replace SQLite and in-process broadcasting for high-throughput/multi-node use.
- [ ] Configure external notification channels and verify alert delivery before relying on on-call workflows.

## Reporting a vulnerability

Do not report vulnerabilities in public issue comments with production tokens or real telemetry. Contact the repository maintainer privately and include reproduction steps with secrets and personal data removed.

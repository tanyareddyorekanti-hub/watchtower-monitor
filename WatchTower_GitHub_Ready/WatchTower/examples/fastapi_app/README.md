# Sample instrumented service

Run this optional example alongside WatchTower to see real application requests appear in the dashboard.

```bash
cd examples/fastapi_app
python -m venv .venv
# activate the venv, then install FastAPI, Uvicorn and the WatchTower SDK dependency
pip install fastapi uvicorn
# Windows PowerShell
$env:PYTHONPATH="../../sdk/python"; $env:WATCHTOWER_API_KEY="YOUR_WATCHTOWER_API_KEY"; uvicorn main:app --reload --port 8010
# macOS/Linux
PYTHONPATH=../../sdk/python WATCHTOWER_API_KEY=YOUR_WATCHTOWER_API_KEY uvicorn main:app --reload --port 8010
```

Try `http://localhost:8010/orders/123`, `/orders/fail` (HTTP 503), and `/slow` (1.25 second response). The SDK emits status and duration telemetry asynchronously.

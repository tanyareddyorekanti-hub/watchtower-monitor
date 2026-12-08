"""Small example service instrumented with the WatchTower Python SDK."""
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from watchtower import WatchTowerClient, WatchTowerMiddleware

client = WatchTowerClient(
    endpoint=os.getenv("WATCHTOWER_URL", "http://localhost:8080"),
    api_key=os.getenv("WATCHTOWER_API_KEY", "replace-me"),
    service="sample-orders-api",
    environment=os.getenv("APP_ENVIRONMENT", "development"),
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    client.close()

app = FastAPI(title="Sample Orders API", lifespan=lifespan)
app.add_middleware(WatchTowerMiddleware, client=client)

@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    if order_id == "fail":
        raise HTTPException(status_code=503, detail="Simulated upstream failure")
    return {"order_id": order_id, "status": "processing"}

@app.get("/slow")
async def slow_endpoint():
    import asyncio
    await asyncio.sleep(1.25)
    return {"status": "slow but successful"}

.PHONY: test frontend verify up down clean

test:
	cd backend && PYTHONPATH=. python -m pytest -q

frontend:
	cd frontend && npm install --no-audit --no-fund && npm run build

verify: test frontend

up:
	docker compose --profile demo up --build -d

down:
	docker compose down

clean:
	docker compose down -v

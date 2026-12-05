PY = ../.venv/bin/python

.PHONY: install seed dev demo tunnel test backtest eval

install:
	python3 -m venv .venv
	.venv/bin/pip install -r backend/requirements.txt
	@if [ -f frontend/package.json ]; then cd frontend && npm ci; fi

seed:
	cd backend && $(PY) -m sentinelle.db.seed --days 4

dev:
	@trap 'kill 0' INT TERM EXIT; \
	(cd backend && $(PY) -m uvicorn sentinelle.api.main:app --reload --port 8000) & \
	(cd frontend && npm run dev) & \
	wait

demo:
	cd frontend && npm run build
	cd backend && $(PY) -m uvicorn sentinelle.api.main:app --host 0.0.0.0 --port 8000

tunnel:
	./scripts/tunnel.sh

test:
	cd backend && $(PY) -m pytest -q

backtest:
	cd backend && $(PY) -m sentinelle.forecast.backtest

eval:
	cd backend && $(PY) -m sentinelle.agents.evaluate --runs 2

PYTHON ?= python
PYTEST ?= $(PYTHON) -m pytest
DOCKER ?= docker
IMAGE ?= bond-engine
WEB_IMAGE ?= bondengine-web

.PHONY: help run install test test-cov bench bench-percentiles eval eval-json docker-build docker-test docker-eval web-install web-api web-dev web-test web-build web-docker web-image web-serve clean

help:
	@echo BondEngine targets
	@echo   make run               Build Docker image and run end-to-end evaluation
	@echo   make install           Install pinned dependencies
	@echo   make test              Run the test suite
	@echo   make test-cov          Run tests with coverage
	@echo   make bench             Run the batch benchmarks
	@echo   make bench-percentiles Print p50/p95/p99 and 1k/10k/100k report
	@echo   make eval              Run the end-to-end evaluation
	@echo   make eval-json         Run evaluation and print JSON
	@echo   make docker-build      Build the Docker image
	@echo   make docker-test       Run tests inside the Docker image
	@echo   make docker-eval       Run evaluation inside the Docker image
	@echo   make web-install       Install web API and frontend dependencies
	@echo   make web-api           Run the FastAPI backend on port 8000
	@echo   make web-dev           Run the Vite frontend on port 5173
	@echo   make web-test          Run the web API tests
	@echo   make web-build         Build the frontend
	@echo   make web-docker        Run the web stack with Docker Compose
	@echo   make web-image         Build the single-container production web image
	@echo   make web-serve         Serve the production web image on port 8080
	@echo   make clean             Remove local test and coverage caches

run: docker-build docker-eval

install:
	$(PYTHON) -m pip install -r requirements.txt

test:
	$(PYTEST) -q

test-cov:
	$(PYTEST) --cov=bondengine --cov-report=term-missing -q

bench:
	$(PYTEST) -m benchmark --benchmark-only -q tests/bench

bench-percentiles:
	$(PYTHON) scripts/run_benchmarks.py

eval:
	$(PYTHON) run_eval.py

eval-json:
	$(PYTHON) run_eval.py --json

web-install:
	$(PYTHON) -m pip install -r web/backend/requirements.txt
	cd web/frontend && npm install

web-api:
	$(PYTHON) -m uvicorn web.backend.app.main:app --reload --port 8000

web-dev:
	cd web/frontend && npm run dev

web-test:
	$(PYTEST) -q web/backend/tests

web-build:
	cd web/frontend && npm run build

web-docker:
	$(DOCKER) compose -f web/docker-compose.yml up --build

web-image:
	$(DOCKER) build -f web/Dockerfile -t $(WEB_IMAGE) .

web-serve:
	$(DOCKER) run --rm -p 8080:8000 -e PORT=8000 $(WEB_IMAGE)

docker-build:
	$(DOCKER) build -t $(IMAGE) .

docker-test:
	$(DOCKER) run --rm $(IMAGE) python -m pytest -q

docker-eval:
	$(DOCKER) run --rm $(IMAGE)

clean:
	$(PYTHON) -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('.pytest_cache', '.hypothesis', '.benchmarks')]"

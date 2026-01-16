# ===== Makefile for LibertyOS VFaaS =====
# Provides single-command startup for:
# - STEP Geometry Microservice (Docker, amd64)
# - VFaaS Engine (FastAPI)
# - Streamlit Portal

PYTHON = .venv/bin/python
UVICORN = .venv/bin/uvicorn

STREAMLIT = .venv/bin/streamlit
STEP_SVC_NAME = step-geom-svc
STEP_SVC_PORT = 9000
API_PORT = 8000
PORTAL_PORT = 8501

# Detect project root
PROJECT_ROOT := $(shell pwd)


# ========= Startup =========

up:
	@echo "Starting STEP Microservice (Docker)..."
	docker rm -f $(STEP_SVC_NAME) >/dev/null 2>&1 || true
	docker run --rm --platform linux/amd64 -d \
		-p $(STEP_SVC_PORT):9000 \
		--name $(STEP_SVC_NAME) \
		$(STEP_SVC_NAME)

	@echo "Starting VFaaS Engine (FastAPI/Uvicorn)..."
	$(UVICORN) app.main:app --reload --port $(API_PORT) &

	@echo "Starting Streamlit Portal..."
	$(STREAMLIT) run streamlit_app.py --server.port $(PORTAL_PORT) &

	@echo "----------------------------------------"
	@echo " VFaaS is running!"
	@echo " STEP SVC      http://localhost:9000/health"
	@echo " API (FastAPI) http://localhost:8000/docs"
	@echo " Portal        http://localhost:8501"
	@echo "----------------------------------------"


# ========= Shutdown =========

down:
	@echo "Stopping STEP Microservice..."
	docker rm -f $(STEP_SVC_NAME) >/dev/null 2>&1 || true

	@echo "Stopping VFaaS Engine..."
	pkill -f "uvicorn app.main:app" || true

	@echo "Stopping Streamlit Portal..."
	pkill -f "streamlit_app.py" || true
	pkill -f streamlit || true

	@echo "All processes stopped."


# ========= Logs =========

logs:
	@echo "--- STEP Microservice Logs ---"
	docker logs -f $(STEP_SVC_NAME)


# ========= Rebuild STEP Service =========

build-step:
	@echo "Rebuilding STEP Geometry Microservice (amd64)..."
	cd geom-svc && docker buildx build --platform linux/amd64 -t $(STEP_SVC_NAME) .


# ========= Health Checks =========

health:
	curl -s http://localhost:9000/health
	curl -s http://localhost:8000/health


# ========= Setup =========

install:
	pip install virtualenv
	virtualenv .venv
	$(PYTHON) -m pip install -r requirements.txt

# Seawright VFaaS

Virtual Factory as a Service — automated CNC quoting engine for LibertyOS.

Accepts CAD files (STEP, STL, OBJ), runs DFM analysis, generates machining
routes, simulates cycle times, and produces quotes with inspection plans.

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Start the API server
uvicorn app.main:app --reload

# Start the operator portal (separate terminal)
streamlit run streamlit_app.py
```

- API docs: http://127.0.0.1:8000/docs
- Operator portal: http://localhost:8501

## Environment Variables

Copy `.env.example` to `.env` and adjust as needed:

| Variable | Default | Description |
|----------|---------|-------------|
| `VFASS_CORS_ORIGINS` | `http://localhost:8501` | Comma-separated allowed origins |
| `VFASS_STEP_URL` | `http://localhost:9000/analyze` | STEP geometry microservice URL |
| `VFASS_UPLOAD_DIR` | `uploads` | Directory for uploaded CAD files |
| `DFM_RULES_PATH` | `config/dfm_rules.yaml` | Path to DFM rule definitions |
| `STOCK_CFG_PATH` | `config/stock.yaml` | Path to stock block catalog |

## Running Tests

```bash
pytest tests/ -v
```

## Project Structure

```
app/
  common/schemas.py        Pydantic data models
  modules/
    geometry/ingest.py     CAD parsing (STEP via microservice, STL/OBJ via trimesh)
    dfm/                   Design-for-manufacturability rule engine
    planner/plan.py        Route planning (metal, foam, hydraulic manifold)
    simulator/sim.py       MRR-based machining time simulation
    costing/cost.py        Material + machining cost estimation
    inspection/plan.py     Inspection plan generation
    quote/                 Quote packaging and PDF generation
  main.py                  FastAPI endpoints
  db.py                    SQLite persistence
config/
  dfm_rules.yaml           DFM rule definitions (27 rules)
  costing.yaml             Pricing, MRR, and machine rates
  stock.yaml               Stock block catalog
geom-svc/                  OpenCascade STEP analysis microservice
streamlit_app.py           Operator portal UI
```

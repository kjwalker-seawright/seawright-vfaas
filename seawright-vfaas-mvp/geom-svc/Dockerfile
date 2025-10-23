# Use a conda-forge base so we can install pythonocc-core reliably
FROM condaforge/miniforge3:24.7.1-0

# (Optional) system libs some OCC builds like to see
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglu1-mesa libxrender1 libxext6 libsm6 \
 && rm -rf /var/lib/apt/lists/*

# Create env with Python 3.10 and deps from conda-forge
# (pin to pydantic 2.x for FastAPI)
RUN conda install -y -c conda-forge \
    python=3.10 \
    pythonocc-core=7.7.2 \
    fastapi \
    uvicorn \
    pydantic=2.* \
 && conda clean -afy

WORKDIR /app
COPY svc.py /app/svc.py

EXPOSE 9000
# Run with the base conda env (already active)
CMD ["uvicorn", "svc:app", "--host", "0.0.0.0", "--port", "9000"]

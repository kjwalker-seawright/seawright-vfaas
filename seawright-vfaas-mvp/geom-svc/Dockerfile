# Use a conda-forge base so we can install pythonocc-core reliably
FROM condaforge/miniforge3:24.7.1-0
# (top stays the same)
FROM --platform=linux/amd64 condaforge/miniforge3:24.7.1-0

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglu1-mesa libxrender1 libxext6 libsm6 && \
    rm -rf /var/lib/apt/lists/*

RUN conda install -y -c conda-forge \
    python=3.10 \
    pythonocc-core=7.7.2 \
    fastapi uvicorn pydantic=2.* numpy && \
    conda clean -afy

# install trimesh via pip (conda build is fine too, pip is lighter here)
RUN pip install --no-cache-dir trimesh==4.4.9

WORKDIR /app
COPY svc.py /app/svc.py

EXPOSE 9000
CMD ["uvicorn", "svc:app", "--host", "0.0.0.0", "--port", "9000"]


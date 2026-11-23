# Live session machine (organisers): Linux, Python 3.12.13, numpy 2.3.5, websockets 16.0, BLAS one thread per bot.
# CPU and memory (6 CPUs, 16 GB, no pinning) are set per container by backtest.py (docker run --cpus 6 --memory 16g).
FROM python:3.12.13-slim
RUN pip install --no-cache-dir numpy==2.3.5 websockets==16.0
RUN useradd --create-home bt
USER bt
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /work

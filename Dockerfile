FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt requirements.lock ./
RUN python -m pip install --no-cache-dir --constraint requirements.lock --requirement requirements.txt
RUN useradd --create-home --user-group --uid 10001 app && chown app:app /app

COPY app.py run.py ./
COPY .streamlit/config.toml .streamlit/
COPY scooter_rebalancing/ scooter_rebalancing/
COPY --chown=app:app benchmarks/ benchmarks/
COPY shared/benchmarks_v2/benchmark.py shared/benchmarks_v2/manifest.json shared/benchmarks_v2/
COPY shared/benchmarks_v2/cases/ shared/benchmarks_v2/cases/
COPY shared/vizualizator.html shared/vizualizator.html

USER app

FROM base AS test
COPY tests/ tests/
COPY shared/benchmarks_v2/generate.py shared/benchmarks_v2/test_benchmark.py shared/benchmarks_v2/
RUN python -m pytest -q

FROM base AS runtime
EXPOSE 8501

HEALTHCHECK --interval=5s --timeout=3s --start-period=15s --retries=5 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2).close()"]

CMD ["python", "-m", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]

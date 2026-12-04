FROM python:3.12-slim AS base
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY common.py .

FROM base AS api
COPY api.py .
CMD ["python", "api.py"]

FROM base AS worker
COPY worker.py .
CMD ["python", "worker.py"]

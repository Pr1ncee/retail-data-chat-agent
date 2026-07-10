FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONUNBUFFERED=1 \
    REPORTS_DB=/data/reports.db \
    CHECKPOINTS_DB=/data/checkpoints.db \
    TRACES_DIR=/data/traces

RUN mkdir -p /data
VOLUME ["/data"]

ENTRYPOINT ["python", "-m", "agent.cli"]

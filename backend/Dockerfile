FROM python:3.10-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-lock.txt /app/backend/
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 payguard \
    && mkdir -p /app/storage \
    && chown payguard:payguard /app/storage
COPY backend /app/backend
COPY data/evaluation.json /app/data/evaluation.json
USER payguard
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

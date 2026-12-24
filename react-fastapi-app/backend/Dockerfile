FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y gcc libpq-dev libffi-dev curl && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better layer caching
COPY react-fastapi-app/backend/requirements.txt .
# Force fresh install with cache busting
RUN pip install --no-cache-dir -r requirements.txt

COPY react-fastapi-app/backend/ .
COPY shared /app/shared
ENV PYTHONPATH=/app:/app/shared/src
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

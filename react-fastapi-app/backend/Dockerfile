FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y gcc libpq-dev libffi-dev curl && rm -rf /var/lib/apt/lists/*
COPY react-fastapi-app/backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
<<<<<<< Updated upstream
COPY . .
COPY ../../shared /app/shared
=======
COPY react-fastapi-app/backend/ .
COPY shared /app/shared
>>>>>>> Stashed changes
ENV PYTHONPATH=/app:/app/shared/src
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

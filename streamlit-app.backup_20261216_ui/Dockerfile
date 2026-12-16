FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONPATH=/app:/app/shared/src
EXPOSE 8501
CMD ["streamlit", "run", "screener_dashboard_final.py", "--server.port=8501", "--server.address=0.0.0.0"]

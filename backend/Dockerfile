FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY tests ./tests

ENV PYTHONPATH=/app
ENV TIDETREASURY_DB=/data/tidetreasury.db
EXPOSE 8000

CMD ["uvicorn", "app.adapters.http_api:app", "--host", "0.0.0.0", "--port", "8000"]

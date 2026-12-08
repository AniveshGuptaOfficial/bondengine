FROM python:3.12.10-slim

WORKDIR /app

COPY requirements.txt requirements.txt
COPY web/backend/requirements.txt web/backend/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r web/backend/requirements.txt

COPY src ./src
COPY web ./web

ENV PYTHONPATH=/app/src
EXPOSE 8000

CMD ["python", "-m", "uvicorn", "web.backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]

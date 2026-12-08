# syntax=docker/dockerfile:1

FROM python:3.12.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY pytest.ini ./
COPY src ./src
COPY tests ./tests
COPY run_eval.py README.md ARCHITECTURE.md Makefile ./

# The benchmark tests are excluded by pytest.ini; this is the normal suite.
RUN python -m pytest -q

CMD ["python", "run_eval.py"]

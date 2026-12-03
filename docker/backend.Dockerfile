FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NACREAI_DATA_DIR=/app/data
WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN python -m pip install --no-cache-dir .
EXPOSE 8000
CMD ["uvicorn", "nacreai.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]


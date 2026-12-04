FROM python:3.11-slim

# Bibliotheques systeme minimales pour la lecture d'images
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# PyTorch CPU d'abord (image plus legere que la version CUDA)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Le code est monte en volume en developpement ; copie pour le livrable final
COPY src/ ./src/
COPY app/ ./app/

ENV PYTHONUNBUFFERED=1

FROM python:3.11-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY scanner.py ./

RUN useradd --create-home --shell /bin/bash scanner \
    && mkdir -p /scan \
    && chown -R scanner:scanner /app /scan
USER scanner

ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "/app/scanner.py"]

FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY config ./config

ENV PYTHONUNBUFFERED=1

# Default: Telegram gateway. Override the command to run the CLI demo instead:
#   docker run ... python -m src.cli_demo --seed
CMD ["python", "-m", "src.telegram_gateway"]

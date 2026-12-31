FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY team_assistant ./team_assistant
COPY handbook ./handbook

ENV PYTHONUNBUFFERED=1

# Default: Telegram gateway. Override the command to run the CLI demo instead:
#   docker run ... python -m team_assistant.cli_demo --seed
CMD ["python", "-m", "team_assistant.telegram_gateway"]

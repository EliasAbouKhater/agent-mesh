FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt requirements-telegram.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-telegram.txt

COPY team_assistant ./team_assistant
COPY handbook ./handbook

ENV PYTHONUNBUFFERED=1

# Default: the Telegram bot. Override the command to use the command line instead:
#   docker run ... python -m team_assistant --seed
CMD ["python", "-m", "team_assistant.channels.telegram_bot"]

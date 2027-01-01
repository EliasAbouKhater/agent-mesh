FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt requirements-telegram.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-telegram.txt

COPY team_assistant ./team_assistant
COPY handbook ./handbook

ENV PYTHONUNBUFFERED=1

# The database and the search index live in /app/data: mount a volume there to keep them.
# Default: bring the index up to date (the first time it downloads a small model), then run the Telegram bot.
# Override the command to use the command line instead:
#   docker run ... python -m team_assistant --seed
CMD ["sh", "-c", "python -m team_assistant.knowledge && exec python -m team_assistant.channels.telegram_bot"]

FROM python:3.12-slim

WORKDIR /app
COPY telegram_bot/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY config/drive_registry.json /config/drive_registry.json
COPY telegram_bot/ .

ENV DRIVE_REGISTRY_PATH=/config/drive_registry.json
CMD ["python", "bot.py"]

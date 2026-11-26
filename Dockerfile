FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY halo_mqtt ./halo_mqtt
RUN pip install --no-cache-dir ".[appium]"

CMD ["python", "-m", "halo_mqtt"]

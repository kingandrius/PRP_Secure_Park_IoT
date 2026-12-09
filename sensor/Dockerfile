FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir paho-mqtt

COPY sensor.py .

# Hardening: run as a normal user, not as root.
# UID 1001 matches the GitHub Actions runner user, so the mounted certs stay readable in CI.
RUN useradd --uid 1001 --no-create-home --shell /usr/sbin/nologin sensor
USER sensor

# -u makes print() show up immediately in docker logs
CMD ["python", "-u", "sensor.py"]

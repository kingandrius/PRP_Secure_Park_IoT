FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir paho-mqtt

COPY sensor.py .

# -u makes print() show up immediately in docker logs
CMD ["python", "-u", "sensor.py"]
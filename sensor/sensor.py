import json
import os
import random
import ssl
import time
import paho.mqtt.client as mqtt

DEVICE_ID = os.environ["DEVICE_ID"]
TOPIC = os.environ["TOPIC"]
BROKER_HOST = os.getenv("BROKER_HOST", "broker")
BROKER_PORT = int(os.getenv("BROKER_PORT", "8883"))

CA_CERT = "/certs/ca.crt"
DEV_CERT = f"/certs/{DEVICE_ID}.crt"
DEV_KEY = f"/certs/{DEVICE_ID}.key"


def send_reading():
    temp = round(random.uniform(19.5, 23.0), 1)
    payload = json.dumps({"device": DEVICE_ID, "temp_c": temp})

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=DEVICE_ID,
        protocol=mqtt.MQTTv5,
    )
    client.tls_set(
        ca_certs=CA_CERT,
        certfile=DEV_CERT,
        keyfile=DEV_KEY,
        tls_version=ssl.PROTOCOL_TLS_CLIENT,
    )

    client.connect(BROKER_HOST, BROKER_PORT, keepalive=15)
    client.loop_start()
    info = client.publish(TOPIC, payload, qos=1)
    info.wait_for_publish(timeout=3)
    client.loop_stop()
    client.disconnect()

    if not info.is_published():
        raise RuntimeError("Broker rejected message (certificate revoked or unauthorized)")

    print(f"[SENT] {TOPIC} -> {payload}")


print(f"Starting simulated sensor: {DEVICE_ID}")

while True:
    try:
        send_reading()
    except Exception as exc:
        print(f"[BLOCKED / ERROR] {DEVICE_ID}: {exc}")
    time.sleep(5)
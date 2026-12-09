import json
import os
import random
import ssl
import threading
import time
import paho.mqtt.client as mqtt

# MODE=mosquitto (default, iteration 1, used by CI) or MODE=azure (iteration 2)
MODE = os.getenv("MODE", "mosquitto").lower()
DEVICE_ID = os.environ["DEVICE_ID"]
INTERVAL = int(os.getenv("INTERVAL", "5"))

# Iteration 1: own Mosquitto broker
BROKER_HOST = os.getenv("BROKER_HOST", "broker")
BROKER_PORT = int(os.getenv("BROKER_PORT", "8883"))

# Iteration 2: Azure IoT Hub
IOT_HUB_HOST = os.getenv("IOT_HUB_HOST", "fonteyn-prp-iot-as01.azure-devices.net")

if MODE == "azure":
    # IoT Hub only accepts this topic for a device; TOPIC can be overridden for the wrong-topic test
    TOPIC = os.getenv("TOPIC", f"devices/{DEVICE_ID}/messages/events/")
else:
    TOPIC = os.environ["TOPIC"]

CA_CERT = "/certs/ca.crt"
DEV_CERT = f"/certs/{DEVICE_ID}.crt"
DEV_KEY = f"/certs/{DEVICE_ID}.key"


def make_payload():
    # Only the device ID and the reading: no booking or guest data (GDPR, data minimisation)
    temp = round(random.uniform(19.5, 23.0), 1)
    return json.dumps({"device": DEVICE_ID, "temp_c": temp})


def send_reading():
    """Iteration 1: Mosquitto with mutual TLS (unchanged)."""
    payload = make_payload()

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


def send_reading_azure():
    """Iteration 2: Azure IoT Hub, MQTT 3.1.1 over TLS 1.2+, X.509 device certificate."""
    payload = make_payload()
    connected = threading.Event()
    result = {}

    def on_connect(client, userdata, flags, reason_code, properties):
        result["rc"] = reason_code
        connected.set()

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=DEVICE_ID,
        protocol=mqtt.MQTTv311,
    )
    # IoT Hub username format; no password, the certificate is the proof of identity
    client.username_pw_set(f"{IOT_HUB_HOST}/{DEVICE_ID}/?api-version=2021-04-12")

    # Check the hub's server certificate against the public root CAs (system bundle),
    # including the hostname, so a spoofed hub is refused
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=DEV_CERT, keyfile=DEV_KEY)
    client.tls_set_context(ctx)
    client.on_connect = on_connect

    client.connect(IOT_HUB_HOST, 8883, keepalive=60)
    client.loop_start()
    try:
        if not connected.wait(timeout=10):
            raise RuntimeError("No answer from IoT Hub within 10 s (TLS or certificate refused?)")
        if result["rc"].is_failure:
            raise RuntimeError(f"IoT Hub refused the connection: {result['rc']}")

        info = client.publish(TOPIC, payload, qos=1)
        info.wait_for_publish(timeout=5)
        if not info.is_published():
            raise RuntimeError("IoT Hub did not confirm the message (no PUBACK, wrong topic or device disabled?)")
    finally:
        client.disconnect()
        client.loop_stop()

    print(f"[SENT] {TOPIC} -> {payload}")


print(f"Starting simulated sensor: {DEVICE_ID} (mode: {MODE}, every {INTERVAL} s)")

while True:
    try:
        if MODE == "azure":
            send_reading_azure()
        else:
            send_reading()
    except Exception as exc:
        print(f"[BLOCKED / ERROR] {DEVICE_ID}: {exc}")
    time.sleep(INTERVAL)

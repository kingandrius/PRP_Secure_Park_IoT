"""Attack scenarios against Azure IoT Hub (iteration 2).

Runs inside the prp-sensor image. Usage:
  python azure_attacks.py nocert      Scenario 1: device connects without a certificate
  python azure_attacks.py wrongtopic  Scenario 2: valid device publishes to another device's topic
  python azure_attacks.py tls         Scenario 4: show the encryption in use, and that plain MQTT (1883) is closed
  python azure_attacks.py spoof       DNS: a server that is not the hub pretends to be the hub
"""
import os
import socket
import ssl
import sys
import threading

import paho.mqtt.client as mqtt

HUB = os.getenv("IOT_HUB_HOST", "fonteyn-prp-iot-as01.azure-devices.net")
DEVICE_ID = os.getenv("DEVICE_ID", "nl-hel-cottage01")
OTHER_DEVICE = os.getenv("OTHER_DEVICE", "nl-hel-cottage02")
DEV_CERT = f"/certs/{DEVICE_ID}.crt"
DEV_KEY = f"/certs/{DEVICE_ID}.key"


def tls_context(with_cert):
    # Same rules as the sensor: public root CAs, hostname check, TLS 1.2 or higher
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if with_cert:
        ctx.load_cert_chain(certfile=DEV_CERT, keyfile=DEV_KEY)
    return ctx


def connect(with_cert):
    """Connect to the hub. Returns (client, reason) where client is None if refused."""
    done = threading.Event()
    result = {}

    def on_connect(client, userdata, flags, reason_code, properties):
        result["rc"] = reason_code
        done.set()

    def on_disconnect(client, userdata, flags, reason_code, properties):
        result.setdefault("disconnect", reason_code)
        done.set()

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=DEVICE_ID,
        protocol=mqtt.MQTTv311,
    )
    client.username_pw_set(f"{HUB}/{DEVICE_ID}/?api-version=2021-04-12")
    client.tls_set_context(tls_context(with_cert))
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    try:
        client.connect(HUB, 8883, keepalive=60)
    except Exception as exc:
        return None, f"connection dropped during TLS handshake ({exc})"

    client.loop_start()
    if not done.wait(timeout=10):
        client.loop_stop()
        return None, "no answer from the hub within 10 s"
    if "rc" not in result:
        client.loop_stop()
        return None, f"hub closed the connection ({result.get('disconnect')})"
    if result["rc"].is_failure:
        client.loop_stop()
        return None, f"hub refused the connection: {result['rc']}"
    return client, "connected"


def scenario_nocert():
    print(f"Scenario 1: '{DEVICE_ID}' connects WITHOUT a certificate")
    client, reason = connect(with_cert=False)
    if client is None:
        print(f"[BLOCKED] {reason}")
    else:
        print("[FAIL] the hub accepted a device without a certificate")
        client.disconnect()
        client.loop_stop()


def scenario_wrongtopic():
    topic = f"devices/{OTHER_DEVICE}/messages/events/"
    print(f"Scenario 2: '{DEVICE_ID}' (valid certificate) publishes to {topic}")
    client, reason = connect(with_cert=True)
    if client is None:
        print(f"[ERROR] could not even connect: {reason}")
        return
    print("Connected with own certificate (expected). Now publishing to the other device's topic...")
    info = client.publish(topic, '{"device": "spoofed", "temp_c": 99.9}', qos=1)
    try:
        info.wait_for_publish(timeout=5)
    except Exception:
        pass
    published = info.is_published()
    still_connected = client.is_connected()
    client.disconnect()
    client.loop_stop()
    if published:
        print("[FAIL] the hub accepted a message on another device's topic")
    else:
        print(f"[BLOCKED] no PUBACK from the hub; client still connected: {still_connected}")


def scenario_tls():
    print(f"Scenario 4: what does someone capturing the traffic to {HUB} see?")
    with socket.create_connection((HUB, 8883), timeout=10) as sock:
        with tls_context(with_cert=True).wrap_socket(sock, server_hostname=HUB) as tls:
            cert = tls.getpeercert()
            subject = dict(x[0] for x in cert["subject"])
            issuer = dict(x[0] for x in cert["issuer"])
            print(f"[ENCRYPTED] protocol: {tls.version()}, cipher: {tls.cipher()[0]}")
            print(f"            hub certificate: {subject.get('commonName')}, issued by {issuer.get('commonName')}")
    try:
        socket.create_connection((HUB, 1883), timeout=5).close()
        print("[FAIL] plain MQTT port 1883 is open")
    except OSError as exc:
        print(f"[BLOCKED] plain MQTT port 1883 is not reachable ({exc.__class__.__name__})")


def scenario_spoof():
    # Simulates a poisoned DNS answer: the hub's name points to a different server.
    # We use www.microsoft.com, which has a real, valid certificate, just not for our hub's name.
    fake = "www.microsoft.com"
    print(f"DNS spoof: the sensor thinks it talks to {HUB}, but DNS sent it to {fake}")
    ip = socket.gethostbyname(fake)
    try:
        with socket.create_connection((ip, 443), timeout=10) as sock:
            with tls_context(with_cert=False).wrap_socket(sock, server_hostname=HUB):
                print("[FAIL] the sensor trusted a server that is not the hub")
    except ssl.SSLCertVerificationError as exc:
        print(f"[BLOCKED] certificate check failed: {exc.verify_message}")


SCENARIOS = {
    "nocert": scenario_nocert,
    "wrongtopic": scenario_wrongtopic,
    "tls": scenario_tls,
    "spoof": scenario_spoof,
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in SCENARIOS:
        print(__doc__)
        sys.exit(1)
    SCENARIOS[sys.argv[1]]()

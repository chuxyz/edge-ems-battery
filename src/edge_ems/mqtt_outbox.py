"""MQTT publisher. SQLite remains the source of truth until QoS 1 PUBACK."""
import json
import logging
import threading
import time
import paho.mqtt.client as mqtt

log = logging.getLogger(__name__)

class MqttOutbox:
    def __init__(self, host, port, topic, store):
        self.host, self.port, self.topic, self.store = host, port, topic, store
        self.connected = threading.Event()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="edge-ems-flow-battery")
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.reconnect_delay_set(min_delay=1, max_delay=5)

    def start(self):
        self.client.connect_async(self.host, self.port, keepalive=20)
        self.client.loop_start()
        threading.Thread(target=self._flush_loop, daemon=True, name="mqtt-outbox").start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            log.info("MQTT connected")
            self.connected.set()
        else:
            log.warning("MQTT connection refused: %s", reason_code)

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self.connected.clear()
        log.warning("MQTT disconnected")

    def _flush_loop(self):
        while True:
            if not self.connected.wait(timeout=0.5):
                continue
            pending = self.store.oldest_pending(limit=50)
            if not pending:
                time.sleep(0.1)
                continue
            for row_id, payload in pending:
                if not self.connected.is_set():
                    break
                try:
                    info = self.client.publish(self.topic, json.dumps(payload), qos=1)
                    info.wait_for_publish(timeout=3)
                    if not info.is_published():
                        break
                    self.store.mark_published(row_id)
                    log.info("Published stored record id=%s timestamp=%s", row_id, payload["timestamp_utc"])
                except Exception:
                    log.exception("Publish failed; record remains pending")
                    break
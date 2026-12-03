import json
import logging
import os
import threading
import time
import uuid
from . import config
from .sensors import SensorSimulator
from .safety import SafetyController
from .storage import TelemetryStore
from .mqtt_outbox import MqttOutbox
from .modbus_server import ModbusRegisterServer
from .http_api import ApiServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(threadName)s %(message)s")
log = logging.getLogger("edge-ems")

def main():
    os.makedirs(os.path.dirname(config.DATABASE_PATH), exist_ok=True)
    sensors = SensorSimulator()
    safety = SafetyController(config.TEMP_TRIP_C)
    store = TelemetryStore(config.DATABASE_PATH)
    mqtt = MqttOutbox(config.MQTT_HOST, config.MQTT_PORT, config.MQTT_TOPIC, store)
    mqtt.start()

    latest = {"sensor": sensors.read()}
    latest_lock = threading.Lock()

    def get_status():
        with latest_lock:
            sensor = dict(latest["sensor"])
        return {"sensor": sensor, **safety.snapshot(), "mqtt_connected": mqtt.connected.is_set(),
                "pending_telemetry": store.pending_count(), "total_telemetry": store.total_count()}

    def modbus_values():
        status = get_status()
        s = status["sensor"]
        return [
            int(s["stack_voltage_v"] * 10),
            int(s["stack_current_a"] * 10),
            int(s["soc_percent"] * 100),
            max(0, min(65535, int((s["electrolyte_temp_c"] + 100) * 10))),
            int(s["pump_flow_lpm"] * 10),
            int(bool(s["bund_leak_alarm"])),
            1 if status["system_state"] == "FAULT_TRIP" else 0,
            status["pump_command"],
            status["discharge_command"],
        ]

    # Safety loop: local and independent of MQTT. Sensor read -> evaluate -> outputs.
    def safety_loop():
        while True:
            sample = sensors.read()
            state = safety.evaluate(sample)
            with latest_lock:
                latest["sensor"] = sample
            if state["system_state"] == "FAULT_TRIP":
                log.error("FAULT_TRIP: %s; pump=0 discharge=0", state["fault_reason"])
            time.sleep(config.SAFETY_INTERVAL_S)

    def telemetry_loop():
        while True:
            with latest_lock:
                sample = dict(latest["sensor"])
            state = safety.snapshot()
            payload = {**sample, "system_state": state["system_state"], "telemetry_id": uuid.uuid4().hex}
            row_id = store.enqueue(payload)  # persist before attempting network delivery
            log.info("Stored telemetry id=%s state=%s pending=%s", row_id, payload["system_state"], store.pending_count())
            time.sleep(config.TELEMETRY_INTERVAL_S)

    ApiServer(config.HTTP_HOST, config.HTTP_PORT, sensors, safety, get_status).start()
    ModbusRegisterServer(config.MODBUS_HOST, config.MODBUS_PORT, modbus_values).start()
    threading.Thread(target=safety_loop, daemon=True, name="safety-loop").start()
    threading.Thread(target=telemetry_loop, daemon=True, name="telemetry-loop").start()
    log.info("Edge EMS started: HTTP :%s, Modbus TCP :%s", config.HTTP_PORT, config.MODBUS_PORT)
    while True:
        time.sleep(60)

if __name__ == "__main__":
    main()
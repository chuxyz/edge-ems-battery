"""Deterministic battery/sensor simulator. Values can be changed via the HTTP API."""
import threading
from datetime import datetime, timezone

class SensorSimulator:
    def __init__(self):
        self._lock = threading.Lock()
        self._temperature = 30.0
        self._leak = False
        self._soc = 65.0
        self._voltage = 1000.0
        self._current = 250.0
        self._flow = 42.0
        self._counter = 0

    def inject(self, temperature=None, leak=None):
        with self._lock:
            if temperature is not None:
                self._temperature = float(temperature)
            if leak is not None:
                self._leak = bool(leak)

    def read(self):
        with self._lock:
            self._counter += 1
            # Deterministic, slowly changing values keep demonstrations repeatable.
            self._soc = max(0.0, min(100.0, self._soc - 0.002))
            return {
                "container_id": "FLOW-BATTERY-001",
                "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "stack_voltage_v": round(self._voltage, 2),
                "stack_current_a": round(self._current, 2),
                "soc_percent": round(self._soc, 2),
                "electrolyte_temp_c": round(self._temperature, 2),
                "pump_flow_lpm": round(self._flow, 2),
                "bund_leak_alarm": self._leak,
            }

    def reset_inputs(self):
        with self._lock:
            self._temperature = 30.0
            self._leak = False
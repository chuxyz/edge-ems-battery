"""Local safety state machine. It has no dependency on MQTT or the internet."""
import threading
import time

class SafetyController:
    def __init__(self, trip_temp_c=38.0):
        self.trip_temp_c = trip_temp_c
        self._lock = threading.Lock()
        self._state = "RUNNING"
        self._reason = None
        self._pump_command = 1
        self._discharge_command = 1
        self._trip_monotonic = None

    def evaluate(self, sensor_data):
        reason = None
        if sensor_data["electrolyte_temp_c"] > self.trip_temp_c:
            reason = f"electrolyte temperature {sensor_data['electrolyte_temp_c']} C > {self.trip_temp_c} C"
        elif sensor_data["bund_leak_alarm"] is True:
            reason = "bund leak alarm asserted"
        if reason:
            with self._lock:
                if self._state != "FAULT_TRIP":
                    # Set state and safe outputs together under one lock.
                    self._state = "FAULT_TRIP"
                    self._reason = reason
                    self._pump_command = 0
                    self._discharge_command = 0
                    self._trip_monotonic = time.monotonic()
        return self.snapshot()

    def reset(self, sensor_data):
        if sensor_data["electrolyte_temp_c"] > self.trip_temp_c or sensor_data["bund_leak_alarm"]:
            return False
        with self._lock:
            self._state = "RUNNING"
            self._reason = None
            self._pump_command = 1
            self._discharge_command = 1
            self._trip_monotonic = None
        return True

    def snapshot(self):
        with self._lock:
            return {
                "system_state": self._state,
                "fault_reason": self._reason,
                "pump_command": self._pump_command,
                "discharge_command": self._discharge_command,
                "trip_monotonic": self._trip_monotonic,
            }
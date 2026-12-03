import threading
import time
from edge_ems.safety import SafetyController
from edge_ems.sensors import SensorSimulator


def test_local_trip_execution_is_under_one_second():
    """Exercise sensor injection -> 50 ms local loop -> safe outputs."""
    sensors = SensorSimulator()
    controller = SafetyController()
    tripped = threading.Event()
    observed = {}

    def local_control_loop():
        while not tripped.is_set():
            result = controller.evaluate(sensors.read())
            if result["system_state"] == "FAULT_TRIP":
                observed.update(result)
                tripped.set()
            time.sleep(0.05)

    worker = threading.Thread(target=local_control_loop, daemon=True)
    worker.start()
    started = time.monotonic()
    sensors.inject(temperature=39.0)
    assert tripped.wait(timeout=1.0), "local safety loop did not trip within one second"
    elapsed = time.monotonic() - started

    assert elapsed < 1.0
    assert observed["system_state"] == "FAULT_TRIP"
    assert observed["pump_command"] == 0
    assert observed["discharge_command"] == 0
from edge_ems.safety import SafetyController

def sample(temp=30.0, leak=False):
    return {"electrolyte_temp_c": temp, "bund_leak_alarm": leak}

def test_temperature_trips_and_zeroes_outputs():
    c = SafetyController()
    result = c.evaluate(sample(temp=38.1))
    assert result["system_state"] == "FAULT_TRIP"
    assert result["pump_command"] == 0
    assert result["discharge_command"] == 0

def test_leak_trips_and_zeroes_outputs():
    c = SafetyController()
    result = c.evaluate(sample(leak=True))
    assert result["system_state"] == "FAULT_TRIP"
    assert result["pump_command"] == 0
    assert result["discharge_command"] == 0

def test_trip_is_latched_until_explicit_reset():
    c = SafetyController()
    c.evaluate(sample(temp=39))
    assert c.evaluate(sample(temp=25))["system_state"] == "FAULT_TRIP"
    assert c.reset(sample(temp=25, leak=False)) is True
    assert c.snapshot()["system_state"] == "RUNNING"

def test_reset_rejected_while_fault_remains():
    c = SafetyController()
    c.evaluate(sample(leak=True))
    assert c.reset(sample(leak=True)) is False
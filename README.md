# Edge EMS – 250 kW Flow Battery Controller

A Python-based Edge Energy Management System (EMS) that simulates a 250 kW stationary flow battery. The controller provides MQTT telemetry, a Modbus TCP interface, autonomous local safety protection and persistent offline telemetry buffering.

## Getting Started

Requires Docker with Docker Compose. From the project root, run:

```powershell
docker compose up --build -d
docker compose ps
```

View the application logs and controller status:

```powershell
docker compose logs --tail 20 edge-ems
curl.exe http://localhost:8080/status
```

The commands below use Windows PowerShell. The Edge EMS application and Mosquitto MQTT broker run as separate containers.

## 1. Simulated Sensors and Modbus/MQTT Publisher

The simulator represents a nominal operating point of 1,000 V and 250 A (250 kW), with an initial state of charge of 65%, electrolyte temperature of 30°C and pump flow of 42 L/min.

JSON telemetry is generated at a nominal two-second interval and published using MQTT QoS 1.

- Broker port: `1883`
- Topic: `site/flow-battery/telemetry`

Subscribe to live telemetry:

```powershell
docker compose exec mosquitto mosquitto_sub -h localhost -p 1883 -t site/flow-battery/telemetry -q 1 -v
```

Example JSON payload:

```json
{
  "sensor": {
    "container_id": "FLOW-BATTERY-001",
    "timestamp_utc": "2026-12-03T14:19:34.605+00:00",
    "stack_voltage_v": 1000.0,
    "stack_current_a": 250.0,
    "soc_percent": 16.0,
    "electrolyte_temp_c": 39.0,
    "pump_flow_lpm": 42.0,
    "bund_leak_alarm": false
  },
  "system_state": "RUNNING",
  "fault_reason": "electrolyte temperature 39.0 C > 38.0 C",
  "pump_command": 1,
  "discharge_command": 1,
  "trip_monotonic": 27078.248558617,
  "mqtt_connected": true,
  "pending_telemetry": 0,
  "total_telemetry": 13109
}
```

### Modbus TCP

The controller exposes read-only holding registers on port `5020` using function code `03`.

| Register (zero-based) | Parameter | Decoding |
|---:|---|---|
| 0 | Stack voltage | Value / 10 (V) |
| 1 | Stack current | Value / 10 (A) |
| 2 | State of charge | Value / 100 (%) |
| 3 | Electrolyte temperature | Value / 10 - 100 (°C) |
| 4 | Pump flow | Value / 10 (L/min) |
| 5 | Bund leak alarm | 0 = false, 1 = true |
| 6 | System state | 0 = RUNNING, 1 = FAULT_TRIP |
| 7 | Pump command | 0 = disabled, 1 = enabled |
| 8 | Discharge command | 0 = disabled, 1 = enabled |

## 2. Offline Safety Trip (< 1 Second)

The local safety loop monitors sensor readings at a nominal 50 ms interval, independently of MQTT connectivity. The controller enters `FAULT_TRIP` if either condition is met:

- `electrolyte_temp_c > 38.0`
- `bund_leak_alarm == true`

Both pump and discharge commands are set to `0`. The fault remains latched until the unsafe condition is cleared and an explicit reset is accepted.

### Disconnect the MQTT broker

Stop only the broker, leaving the Edge EMS container running:

```powershell
docker compose stop mosquitto
curl.exe http://localhost:8080/status
```

Confirm `mqtt_connected` is `false` before proceeding. Restore safe inputs and reset the controller:

```powershell
curl.exe "http://localhost:8080/inject?temp=30&leak=false"
curl.exe http://localhost:8080/reset
curl.exe http://localhost:8080/status
```

Confirm the controller is `RUNNING` and MQTT remains disconnected.

### Test A: Excessive temperature

Inject 39°C and measure the elapsed time until the status response is received:

```powershell
curl.exe "http://localhost:8080/inject?temp=30
```

Expected status fields:

```json
{
  "system_state": "FAULT_TRIP",
  "pump_command": 0,
  "discharge_command": 0,
  "mqtt_connected": false
}
```

### Test B: Bund leak alarm

Clear the temperature fault and reset the controller:

```powershell
curl.exe "http://localhost:8080/inject?temp=30&leak=false"
curl.exe http://localhost:8080/reset
curl.exe http://localhost:8080/status
```

Confirm `RUNNING` with MQTT disconnected, then inject the leak alarm:

```powershell
curl.exe "http://localhost:8080/inject?leak=true
```

The expected safety state and output commands are the same as Test A, with `fault_reason` reporting `bund leak alarm asserted`.

**Acceptance criteria:** both tests must report `FAULT_TRIP`, zero pump and discharge commands, `mqtt_connected: false`, and a measured elapsed time below 1,000 ms. The measurement includes HTTP overhead and a 100 ms observation delay, providing a conservative upper bound when the expected state is observed. Actual results depend on the execution environment.

## 3. Zero-Data-Loss Local Buffering

Every telemetry record is committed to SQLite before MQTT publication. The database is stored at `/data/telemetry.db` in the persistent Docker volume `edge_data`.

During an MQTT outage, unsent records remain in SQLite. Once the broker reconnects, the publisher retrieves pending records in ascending database ID order, preserving their original acquisition order and timestamps. Each record is marked as published only after MQTT QoS 1 acknowledgement (PUBACK).

### Verify offline buffering

With the broker still stopped, check the status twice, several seconds apart:

```powershell
curl.exe http://localhost:8080/status
Start-Sleep -Seconds 6
curl.exe http://localhost:8080/status
```

The `pending_telemetry` count should increase. Inspect the oldest unsent records directly:

```powershell
docker compose exec edge-ems python -c "import sqlite3; db=sqlite3.connect('/data/telemetry.db'); print(db.execute('SELECT id, timestamp_utc, published FROM telemetry WHERE published=0 ORDER BY id LIMIT 10').fetchall())"
```

A `published` value of `0` indicates a pending record.

### Verify automatic recovery

Clear the simulated fault, reset, and restart only the broker:

```powershell
curl.exe "http://localhost:8080/inject?temp=30&leak=false"
curl.exe http://localhost:8080/reset
docker compose start mosquitto
```

Inspect the logs and status after reconnection:

```powershell
docker compose logs --tail 50 edge-ems
curl.exe http://localhost:8080/status
```

Expected behaviour:

- MQTT reconnects automatically without restarting the Edge EMS application.
- Pending records are published in ascending record ID order with their original timestamps.
- `pending_telemetry` returns to `0` after the backlog is acknowledged (a new sample may briefly be pending).

## Automated Tests

```powershell
docker compose run --rm --no-deps edge-ems pytest -v
```

The six tests cover temperature and leak protection, zero output commands, fault latching, reset rejection, ordered SQLite retrieval and a local temperature trip within one second. The latency test runs without an MQTT client; the offline procedures above verify the deployed application.

## Scope and Limitations

This is a software simulation, not a certified battery protection system. Safety commands are simulated, and current and flow readings do not model actuator feedback. Polling intervals are nominal, temperature readings are rounded to two decimal places, and the fault latch is not retained across application restarts. SQLite protects committed telemetry during communication outages while storage remains available; MQTT QoS 1 can produce duplicate deliveries. The database has no retention or disk-full handling, and the local interfaces are intended for controlled testing.

## Shutdown

```powershell
docker compose down
```

Persistent volumes are retained. Avoid `docker compose down -v` unless stored telemetry and broker data are intentionally being deleted.

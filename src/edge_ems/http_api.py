"""Tiny local demo API for fault injection and status inspection."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import threading

class ApiServer:
    def __init__(self, host, port, sensors, safety, get_status):
        self.host, self.port = host, port
        self.sensors, self.safety, self.get_status = sensors, safety, get_status

    def start(self):
        sensors, safety, get_status = self.sensors, self.safety, self.get_status
        class Handler(BaseHTTPRequestHandler):
            def _send(self, code, data):
                body = json.dumps(data, indent=2).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/status":
                    self._send(200, get_status())
                elif parsed.path == "/inject":
                    q = parse_qs(parsed.query)
                    temp = q.get("temp", [None])[0]
                    leak = q.get("leak", [None])[0]
                    sensors.inject(temperature=temp, leak=(leak.lower() == "true") if leak is not None else None)
                    self._send(200, {"injected_temperature_c": temp, "injected_leak": leak})
                elif parsed.path == "/reset":
                    ok = safety.reset(sensors.read())
                    self._send(200 if ok else 409, {"reset": ok, "message": "Reset accepted" if ok else "Clear the fault condition before reset"})
                else:
                    self._send(404, {"error": "Use /status, /inject?temp=39, /inject?leak=true or /reset"})

            def log_message(self, fmt, *args):
                print("HTTP:", fmt % args)
        server = ThreadingHTTPServer((self.host, self.port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True, name="http-api").start()
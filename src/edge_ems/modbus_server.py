"""Small Modbus TCP simulator (function 03: read holding registers).

Register map (16-bit unsigned):
  0: stack voltage in 0.1 V
  1: stack current in 0.1 A
  2: SOC in 0.01 %
  3: electrolyte temperature in 0.1 C, offset by 1000
  4: pump flow in 0.1 L/min
  5: bund leak alarm (0/1)
  6: system state (0=RUNNING, 1=FAULT_TRIP)
  7: pump command (0/1)
  8: discharge command (0/1)
This is a demo server, not a certified Modbus implementation.
"""
import socket
import struct
import threading

class ModbusRegisterServer:
    def __init__(self, host, port, get_values):
        self.host, self.port, self.get_values = host, port, get_values
        self.stop_event = threading.Event()

    def start(self):
        threading.Thread(target=self._serve, daemon=True, name="modbus-server").start()

    def _serve(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.port))
        server.listen(5)
        server.settimeout(1)
        while not self.stop_event.is_set():
            try:
                conn, _ = server.accept()
            except socket.timeout:
                continue
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()
        server.close()

    def _client(self, conn):
        with conn:
            while not self.stop_event.is_set():
                header = self._recv_exact(conn, 7)
                if not header:
                    return
                txid, proto, length, unit = struct.unpack(">HHHB", header)
                pdu = self._recv_exact(conn, length - 1)
                if not pdu:
                    return
                if pdu[0] != 3 or len(pdu) != 5:
                    response = bytes([pdu[0] | 0x80, 1])
                else:
                    start, count = struct.unpack(">HH", pdu[1:])
                    values = self.get_values()
                    if count < 1 or count > 20 or start + count > len(values):
                        response = bytes([3 | 0x80, 2])
                    else:
                        selected = values[start:start + count]
                        response = bytes([3, len(selected) * 2]) + b"".join(struct.pack(">H", v) for v in selected)
                packet = struct.pack(">HHHB", txid, 0, len(response) + 1, unit) + response
                conn.sendall(packet)

    @staticmethod
    def _recv_exact(conn, n):
        data = b""
        while len(data) < n:
            chunk = conn.recv(n - len(data))
            if not chunk:
                return None
            data += chunk
        return data
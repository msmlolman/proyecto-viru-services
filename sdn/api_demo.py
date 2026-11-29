"""Servicio HTTP de prueba para transferir datos sintéticos dentro de Mininet."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import isfinite


class TelemetriaDemo(BaseHTTPRequestHandler):
    def responder(self, estado, datos):
        mensaje = json.dumps(datos).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(mensaje)))
        self.end_headers()
        self.wfile.write(mensaje)

    def do_GET(self):
        if self.path != "/telemetria.json":
            self.responder(404, {"error": "ruta desconocida"})
            return
        self.responder(200, {"simulada": True, "canal": "CAN-01", "caudal_lps": 135})

    def do_POST(self):
        if self.path != "/api/ingest/transacciones":
            self.responder(404, {"error": "ruta desconocida"})
            return

        try:
            longitud = int(self.headers.get("Content-Length", "0"))
            if not 0 < longitud <= 1024:
                raise ValueError("longitud inválida")
            lectura = json.loads(self.rfile.read(longitud))
            if not isinstance(lectura, dict) or lectura.get("simulada") is not True:
                raise ValueError("se requiere una lectura simulada")
            caudal = lectura.get("caudal_lps")
            if type(caudal) not in (int, float) or not isfinite(caudal) or caudal < 0:
                raise ValueError("caudal inválido")
        except (ValueError, OverflowError):
            self.responder(400, {"error": "se requiere caudal_lps válido y simulada=true"})
            return

        self.responder(202, {"simulada": True, "caudal_lps": caudal})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="10.77.0.3")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    with ThreadingHTTPServer((args.bind, args.port), TelemetriaDemo) as api:
        api.serve_forever()

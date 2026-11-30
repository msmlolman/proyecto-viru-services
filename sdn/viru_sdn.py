"""Laboratorio Virú con Mininet, Open vSwitch y OpenDaylight.

h2 sirve HTTPS con Caddy, h3 responde un JSON de prueba y h4 escucha en TCP 5432.
Los servicios del laboratorio reproducen puertos de la arquitectura de Virú.
En la VM de Azure, --azure añade acceso al Caddy desplegado desde G2.
"""

import argparse
from datetime import datetime, timezone
from getpass import getpass
from ipaddress import ip_network
import json
import os
from pathlib import Path
import re
from subprocess import DEVNULL, TimeoutExpired, run
import sys
from tempfile import TemporaryDirectory
from time import sleep

import requests
from mininet.cli import CLI
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController


HOST_PORTS = {
    1: (1, 1), 2: (2, 1), 3: (3, 1), 4: (3, 2),
    5: (1, 2), 6: (1, 3), 7: (1, 4), 8: (1, 5),
}
LINKS = [(1, 2, 6, 2), (2, 3, 3, 3), (1, 3, 7, 4)]
INVENTORY = "/opendaylight-inventory:nodes"
DROP = [{"order": 0, "drop-action": {}}]
FAILOVER = [{"order": 0, "group-action": {"group-id": 1}}]
AZURE_GATEWAY = 6
AZURE_ENTRY = 9
AZURE_PORT = 5
AZURE_IP = f"10.77.0.{AZURE_ENTRY}"


def output(port, order=0):
    return {
        "order": order,
        "output-action": {"output-node-connector": str(port), "max-length": 0},
    }


def find_restconf(session):
    addresses = (
        "http://127.0.0.1:8182/restconf/data",
        "http://127.0.0.1:8181/rests/data",
    )
    expected = {"openflow:1", "openflow:2", "openflow:3"}
    last_status = {}
    for _ in range(15):
        for address in addresses:
            try:
                response = session.get(address + INVENTORY, params={"content": "nonconfig"},
                                       timeout=2)
                last_status[address] = response.status_code
                if response.ok:
                    inventory = response.json()
                    nodes = inventory.get("opendaylight-inventory:nodes", inventory.get("nodes", {}))
                    if expected <= {node["id"] for node in nodes.get("node", [])}:
                        return address
            except requests.RequestException as error:
                last_status[address] = type(error).__name__
        sleep(1)
    raise RuntimeError(f"RESTCONF no muestra los tres switches: {last_status}")


def install_rules(session, address, qos, azure=False):
    def put(switch, resource, kind, item):
        url = f"{address}{INVENTORY}/node=openflow%3A{switch}/{resource}"
        response = session.put(url, json={f"flow-node-inventory:{kind}": [item]}, timeout=8)
        if not response.ok:
            raise RuntimeError(f"RESTCONF {response.status_code} para {url}: {response.text}")

    def flow(switch, name, priority, match, actions):
        put(switch, f"flow-node-inventory:table=0/flow={name}", "flow", {
            "id": name, "flow-name": name, "table_id": 0, "priority": priority,
            "idle-timeout": 0, "hard-timeout": 0, "match": match,
            "instructions": {"instruction": [
                {"order": 0, "apply-actions": {"action": actions}},
            ]},
        })

    def tcp(switch, ingress, source, destination, port, actions, reply=False, deny=False):
        port_field = "tcp-source-port" if reply else "tcp-destination-port"
        prefix = "drop" if deny else "allow"
        flow(switch, f"{prefix}-{source}-{destination}-{ingress}", 200 if deny else 100, {
            "in-port": f"openflow:{switch}:{ingress}",
            "ethernet-match": {"ethernet-type": {"type": 2048}},
            "ipv4-source": f"10.77.0.{source}/32",
            "ipv4-destination": f"10.77.0.{destination}/32",
            "ip-match": {"ip-protocol": 6},
            port_field: port,
        }, actions)

    for switch, ports in ((1, (7, 6)), (3, (4, 3))):
        put(switch, "flow-node-inventory:group=1", "group", {
            "group-id": 1, "group-type": "group-ff",
            "buckets": {"bucket": [
                {"bucket-id": index, "watch_port": port, "watch_group": 4294967295,
                 "action": [output(port)]}
                for index, port in enumerate(ports)
            ]},
        })

    for switch in (1, 2, 3):
        flow(switch, "drop-default", 1, {}, DROP)

    routes = [
        (1, 2, 443, [(1, 1, 6), (2, 2, 1)]),
        (2, 3, 8080, [(2, 1, 3), (3, 3, 1)]),
        (3, 4, 5432, [(3, 1, 2)]),
    ]
    for source, destination, port, path in routes:
        for switch, ingress, egress in path:
            tcp(switch, ingress, source, destination, port, [output(egress)])
            tcp(switch, egress, destination, source, port, [output(ingress)], reply=True)

    to_app = [output(1)]
    if qos:
        to_app = [{"order": 0, "set-queue-action": {"queue-id": 1}}, output(1, 1)]

    ingress_routes = [(gateway, 3, 8080, 1, to_app) for gateway in range(5, 9)]
    if azure:
        ingress_routes.append((AZURE_GATEWAY, AZURE_ENTRY, 443, AZURE_PORT, [output(AZURE_PORT)]))
    for gateway, destination, port, destination_port, actions in ingress_routes:
        gateway_port = HOST_PORTS[gateway][1]
        tcp(1, gateway_port, gateway, destination, port, FAILOVER)
        tcp(2, 2, gateway, destination, port, [output(3)])
        for ingress in (3, 4):
            tcp(3, ingress, gateway, destination, port, actions)
        tcp(3, destination_port, destination, gateway, port, FAILOVER, reply=True)
        tcp(2, 3, destination, gateway, port, [output(2)], reply=True)
        for ingress in (6, 7):
            tcp(1, ingress, destination, gateway, port, [output(gateway_port)], reply=True)

    blocked = [(1, 3, 8080)] + [(h, 4, 5432) for h in (1, 2, 5, 6, 7, 8)]
    for source, destination, port in blocked:
        switch, ingress = HOST_PORTS[source]
        tcp(switch, ingress, source, destination, port, DROP, deny=True)


def comprobar_subred():
    rutas = run(["ip", "-j", "-4", "route", "show", "table", "all"],
                capture_output=True, text=True, check=True)
    subred = ip_network("10.77.0.0/24")
    for ruta in json.loads(rutas.stdout):
        destino = ruta.get("dst", "default")
        if destino != "default" and subred.overlaps(ip_network(destino, strict=False)):
            raise RuntimeError(f"La ruta existente {destino} se superpone con la subred de Mininet.")


class AzureCLI(CLI):
    def do_ingesta_azure(self, line):
        """ingesta_azure normal|crecida: envía CAN-01 desde G2 y verifica PostgreSQL."""
        escenario = line.strip()
        if escenario not in ("normal", "crecida"):
            print("Uso: ingesta_azure normal | ingesta_azure crecida")
            return
        try:
            self.enviar_lectura(escenario)
        except (RuntimeError, ValueError, OSError, TimeoutExpired) as error:
            print(f"Prueba incompleta: {error}")

    def enviar_lectura(self, escenario):
        # El simulador y el laboratorio viven en el mismo repositorio.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        try:
            import simular_telemetria as demo
        finally:
            sys.path.pop(0)

        codigo = "CAN-01"
        nodo = demo.consulta(demo.CATALOGO_SQL).get(codigo)
        if not nodo or not re.fullmatch(r"[0-9a-fA-F]{16}", nodo.get("dev_eui") or ""):
            raise RuntimeError(f"{codigo} debe estar activo y tener un DevEUI válido.")
        if escenario == "crecida" and nodo["alto"] is None:
            raise RuntimeError(f"{codigo} requiere un umbral alto simulado para la crecida.")

        clave = demo.leer_clave()
        marca = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
        variables = demo.mediciones(codigo, nodo, escenario, codigo)
        datos = {"devEui": nodo["dev_eui"], "medidoEn": marca, "simulada": True, "variables": variables}
        gateway = self.mn[f"h{AZURE_GATEWAY}"]
        respuesta = run(
            ["mnexec", "-a", str(gateway.pid), "curl", "-q", "--noproxy", "*",
             "-sS", "--max-time", "10", "--resolve", f"{demo.DOMINIO}:443:{AZURE_IP}",
             "--output", "/dev/null", "--write-out", "%{http_code}", "--header", "@-",
             "--data-binary", json.dumps(datos), f"https://{demo.DOMINIO}/api/ingest/transacciones"],
            input=f"X-API-Key: {clave}\nContent-Type: application/json\n",
            capture_output=True, text=True, timeout=15,
        )
        if respuesta.returncode:
            raise RuntimeError(f"HTTPS desde G2: {respuesta.stderr.strip()}")
        if respuesta.stdout != "202":
            raise RuntimeError(f"Caddy/Spring Boot devolvió HTTP {respuesta.stdout}, se esperaba 202.")

        caudal = next(variable["valor"] for variable in variables if variable["nombre"] == "caudal")
        print(f"G2 (h6) | {codigo} | {caudal:g} L/s | HTTP 202 | UTC {marca}")
        prueba = demo.consulta(demo.EVIDENCIA_SQL, marca)
        filas = prueba["lecturas"].get(codigo, 0)
        if filas != len(variables):
            raise RuntimeError(f"PostgreSQL devolvió {filas} de {len(variables)} filas en esa marca.")
        print(f"PostgreSQL {prueba['base']}:{prueba['puerto']} | {filas} filas para ese mismo reporte.")
        for aviso in prueba["alertas"]:
            print(f"Aviso #{aviso['id']} | {aviso['tipo']} | {aviso['entregas']} entregas.")


def run_lab(directory, session, qos, azure):
    cert, key = directory / "lab.crt", directory / "lab.key"
    run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
         "-keyout", str(key), "-out", str(cert),
         "-subj", "/CN=10.77.0.2", "-addext", "subjectAltName=IP:10.77.0.2"],
        stdout=DEVNULL, stderr=DEVNULL, check=True)
    os.environ["VIRU_CERT"] = str(cert)
    caddyfile = directory / "Caddyfile"
    caddyfile.write_text(
        "{\n  admin off\n  auto_https disable_redirects\n}\n"
        "https://10.77.0.2 {\n"
        f"  tls {cert} {key}\n"
        "  reverse_proxy 10.77.0.3:8080\n}\n",
        encoding="utf-8",
    )

    if azure:
        comprobar_subred()
    net = Mininet(controller=None, switch=OVSSwitch, autoStaticArp=True)
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    for switch in (1, 2, 3):
        net.addSwitch(f"s{switch}", dpid=f"{switch:016x}",
                      protocols="OpenFlow13", failMode="secure")
    for host, (switch, port) in HOST_PORTS.items():
        net.addHost(f"h{host}", ip=f"10.77.0.{host}/24", mac=f"02:00:00:00:00:{host:02x}")
        net.addLink(f"h{host}", f"s{switch}", port2=port)
    if azure:
        # Este extremo del veth pertenece al Ubuntu donde escucha el Caddy real.
        net.addHost(f"h{AZURE_ENTRY}", ip=f"{AZURE_IP}/24", mac="02:00:00:00:00:09", inNamespace=False)
        net.addLink(f"h{AZURE_ENTRY}", "s3", port2=AZURE_PORT)
    for source, destination, source_port, destination_port in LINKS:
        net.addLink(f"s{source}", f"s{destination}", port1=source_port, port2=destination_port)

    processes = []
    qos_objects = []
    try:
        net.start()
        if not net.waitConnected(timeout=15):
            raise RuntimeError("OVS no conectó con OpenDaylight en 127.0.0.1:6653.")
        address = find_restconf(session)
        if qos:
            result = run(["ovs-vsctl", "--", "set", "Port", "s3-eth1", "qos=@qos",
                          "--", "--id=@qos", "create", "QoS", "type=linux-htb",
                          "other-config:max-rate=10000000", "queues:1=@queue",
                          "--", "--id=@queue", "create", "Queue",
                          "other-config:min-rate=5000000", "other-config:max-rate=10000000",
                          "other-config:priority=0"],
                         capture_output=True, text=True, check=True)
            qos_objects = result.stdout.split()
        install_rules(session, address, qos, azure)
        services = [
            ("h2", ["caddy", "run", "--config", str(caddyfile), "--adapter", "caddyfile"]),
            ("h3", [sys.executable, str(Path(__file__).with_name("api_demo.py").resolve())]),
            ("h4", ["nc", "-lk", "10.77.0.4", "5432"]),
        ]
        for host, args in services:
            with (directory / f"{host}.log").open("wb") as log:
                processes.append(net[host].popen(args, stdin=DEVNULL, stdout=log, stderr=log))
        print(f"RESTCONF: {address} | switches: openflow:1, openflow:2, openflow:3")
        print(f"Certificado del laboratorio: {cert}")
        print(f"Registros de h2, h3 y h4: {directory}")
        if azure:
            print(f"Entrada a Caddy de Azure: h9 {AZURE_IP}:443. Ejecuta ingesta_azure normal.")
            AzureCLI(net)
        else:
            CLI(net)
    finally:
        for process in processes:
            process.terminate()
        if len(qos_objects) == 2:
            run(["ovs-vsctl", "--", "--if-exists", "clear", "Port", "s3-eth1", "qos",
                 "--", "--if-exists", "destroy", "QoS", qos_objects[0],
                 "--", "--if-exists", "destroy", "Queue", qos_objects[1]], check=False)
        net.stop()


def main():
    parser = argparse.ArgumentParser(description="Laboratorio SDN de Virú")
    parser.add_argument("--qos", action="store_true", help="Clasifica la ingesta en la cola 1")
    parser.add_argument("--azure", action="store_true", help="Integra G2 con Caddy en esta VM de Azure")
    args = parser.parse_args()
    with requests.Session() as session, TemporaryDirectory(prefix="viru-sdn-") as directory:
        session.trust_env = False
        session.auth = ("admin", getpass("Contraseña RESTCONF del laboratorio: "))
        session.headers.update({"Accept": "application/yang-data+json",
                                "Content-Type": "application/yang-data+json"})
        run_lab(Path(directory), session, args.qos, args.azure)


if __name__ == "__main__":
    main()

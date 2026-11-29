"""Laboratorio Virú con Mininet, Open vSwitch y OpenDaylight.

h2 sirve HTTPS con Caddy, h3 responde un JSON de prueba y h4 escucha en TCP 5432.
Los servicios del laboratorio reproducen puertos de la arquitectura de Virú.
"""

import argparse
from getpass import getpass
from pathlib import Path
from subprocess import DEVNULL, run
import sys
from tempfile import TemporaryDirectory
from time import sleep
import os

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


def install_rules(session, address, qos):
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

    for gateway in range(5, 9):
        gateway_port = HOST_PORTS[gateway][1]
        tcp(1, gateway_port, gateway, 3, 8080, FAILOVER)
        tcp(2, 2, gateway, 3, 8080, [output(3)])
        for ingress in (3, 4):
            tcp(3, ingress, gateway, 3, 8080, to_app)
        tcp(3, 1, 3, gateway, 8080, FAILOVER, reply=True)
        tcp(2, 3, 3, gateway, 8080, [output(2)], reply=True)
        for ingress in (6, 7):
            tcp(1, ingress, 3, gateway, 8080, [output(gateway_port)], reply=True)

    blocked = [(1, 3, 8080)] + [(h, 4, 5432) for h in (1, 2, 5, 6, 7, 8)]
    for source, destination, port in blocked:
        switch, ingress = HOST_PORTS[source]
        tcp(switch, ingress, source, destination, port, DROP, deny=True)


def run_lab(directory, session, qos):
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

    net = Mininet(controller=None, switch=OVSSwitch, autoStaticArp=True)
    net.addController("c0", controller=RemoteController, ip="127.0.0.1", port=6653)
    for switch in (1, 2, 3):
        net.addSwitch(f"s{switch}", dpid=f"{switch:016x}",
                      protocols="OpenFlow13", failMode="secure")
    for host, (switch, port) in HOST_PORTS.items():
        net.addHost(f"h{host}", ip=f"10.77.0.{host}/24", mac=f"02:00:00:00:00:{host:02x}")
        net.addLink(f"h{host}", f"s{switch}", port2=port)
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
        install_rules(session, address, qos)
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
    args = parser.parse_args()
    with requests.Session() as session, TemporaryDirectory(prefix="viru-sdn-") as directory:
        session.trust_env = False
        session.auth = ("admin", getpass("Contraseña RESTCONF del laboratorio: "))
        session.headers.update({"Accept": "application/yang-data+json",
                                "Content-Type": "application/yang-data+json"})
        run_lab(Path(directory), session, args.qos)


if __name__ == "__main__":
    main()

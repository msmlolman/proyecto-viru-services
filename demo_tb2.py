"""Pruebas de Virú dentro de la VM de Azure, con datos ficticios."""

import argparse
import base64
import json
import re
import subprocess
import sys
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from getpass import getpass
from http.client import HTTPConnection, HTTPException
from time import monotonic, sleep

import simular_telemetria as telemetria


DURACION = 600
FACTOR = 5
GATEWAYS_CANALES = (
    2, 2, 4, 2, 3, 3, 2, 1, 3, 2, 4, 2, 4, 4, 1, 1, 2, 1, 3, 2,
)
GATEWAY_NODO = dict(zip(telemetria.CANALES, GATEWAYS_CANALES, strict=True))
GATEWAY_NODO.update({"HID-01": 1, "HID-02": 2, "HID-03": 4, "MET-01": 3})

ESTADO_RIO_SQL = """
SELECT json_build_object('ultimo', (
    SELECT t.estado
    FROM app_pc4.transaccion t
    JOIN app_pc4.dispositivo d ON d.id = t.dispositivo_id
    WHERE d.codigo = 'HID-01' AND t.estado <> 'PENDIENTE'
    ORDER BY t.esperado_en DESC, t.id DESC LIMIT 1
));
"""

VERIFICAR_SQL = """
WITH previstas AS (
    SELECT codigo, medida, variables
    FROM jsonb_to_recordset(:'marca'::jsonb)
    AS x(codigo text, medida timestamptz, variables integer)
), persistidas AS (
    SELECT p.codigo, p.medida, p.variables, count(l.id) AS filas
    FROM previstas p
    LEFT JOIN app_pc4.dispositivo d ON d.codigo = p.codigo
    LEFT JOIN app_pc4.lectura l ON l.dispositivo_id = d.id
        AND l.medido_en = p.medida AND l.simulada
    GROUP BY p.codigo, p.medida, p.variables
), avisos AS (
    SELECT count(DISTINCT m.id) AS cantidad, max(m.id) AS id, count(e.id) AS entregas
    FROM app_pc4.mensaje m
    JOIN app_pc4.dispositivo d ON d.id = m.canal_id
    JOIN previstas p ON p.codigo = d.codigo AND p.medida = m.medido_en
    LEFT JOIN app_pc4.entrega e ON e.mensaje_id = m.id
    WHERE d.codigo = 'CAN-01' AND m.simulada AND m.tipo = 'ALERTA_ALTO_CAUDAL'
)
SELECT json_build_object(
    'base', current_database(), 'puerto', current_setting('port'),
    'nodos', count(DISTINCT codigo) FILTER (WHERE filas > 0),
    'reportes', count(*) FILTER (WHERE filas > 0),
    'filas', coalesce(sum(filas), 0),
    'diferencias', count(*) FILTER (WHERE filas <> variables),
    'aviso', (SELECT row_to_json(avisos) FROM avisos)
)
FROM persistidas;
"""


@dataclass(frozen=True)
class Evento:
    entrega: int
    medida: int
    codigo: str
    secuencia: int
    clase: str = "lectura"


def planificar(catalogo):
    frecuencias = {"CAUDALIMETRO_RIO": 300, "CAUDALIMETRO_CANAL": 600, "ESTACION_METEO": 900}
    eventos = []
    for codigo in ("HID-01", *[c for c in telemetria.NODOS if c != "HID-01"]):
        nodo = catalogo.get(codigo)
        tipo = telemetria.TIPO_NODO[codigo]
        if (not nodo or nodo["tipo"] != tipo or nodo["intervalo"] != frecuencias[tipo]
                or not re.fullmatch(r"[0-9a-fA-F]{16}", nodo["dev_eui"] or "")):
            raise RuntimeError(f"Revisa el código, tipo, DevEUI e intervalo activo de {codigo}.")
        periodo = nodo["intervalo"] // FACTOR
        for secuencia, segundo in enumerate(range(0, DURACION, periodo), start=1):
            if codigo == "HID-01" and 0 < segundo < 540:
                eventos.append(Evento(segundo, segundo, codigo, secuencia, "omision"))
                continue
            demora = 20 if codigo == "CAN-05" and segundo == 120 else 0
            eventos.append(Evento(segundo + demora, segundo, codigo, secuencia))
            if codigo == "CAN-01" and segundo == 240:
                eventos.append(Evento(segundo + 1, segundo, codigo, secuencia, "reentrega"))
    eventos.extend((
        Evento(300, 300, "CAN-07", 0, "invalida"),
        Evento(510, 510, "HID-01", 0, "ver_perdida"),
        Evento(550, 550, "HID-01", 0, "ver_recuperacion"),
    ))
    return sorted(eventos, key=lambda evento: evento.entrega)


def recibir_en_gateway(evento, nodo, marca, variables):
    """Construye un sobre simulado con campos del uplink publicado por el LNS."""
    codigo_gateway = GATEWAY_NODO[evento.codigo]
    return {
        "PayloadData": base64.b64encode(json.dumps(variables).encode("utf-8")).decode("ascii"),
        "WirelessMetadata": {
            "LoRaWAN": {
                "DevEui": nodo["dev_eui"],
                "FCnt": evento.secuencia,
                "Timestamp": marca,
                "Gateways": [{"GatewayEui": f"{codigo_gateway:016x}"}],
            }
        },
    }


def normalizar(uplink):
    metadata = uplink["WirelessMetadata"]["LoRaWAN"]
    return {
        "devEui": metadata["DevEui"],
        "medidoEn": metadata["Timestamp"],
        "simulada": True,
        "variables": json.loads(base64.b64decode(uplink["PayloadData"], validate=True)),
    }


def ejecutar_telemetria():
    catalogo = telemetria.consulta(telemetria.CATALOGO_SQL)
    eventos = planificar(catalogo)
    tolerancia = catalogo["HID-01"]["tolerancia"]
    if tolerancia > 120 or catalogo["CAN-01"]["alto"] is None:
        raise RuntimeError("La demo requiere tolerancia de HID-01 de hasta 120 s y umbral alto simulado en CAN-01.")
    clave = telemetria.leer_clave()
    previstas = []
    errores = []
    conteo = Counter()
    base_utc = datetime.now(timezone.utc)
    inicio = monotonic()
    print(f"Inicio UTC {base_utc.isoformat()} | 10 min | períodos 60, 120 y 180 s", flush=True)
    print("Pasarelas: G1 Santa Mercedes, G2 Caray, G3 Choloque, G4 San Juan.", flush=True)
    print(f"HID-01 conserva plazo real de {300 + tolerancia} s para detectar pérdida.", flush=True)

    for evento in eventos:
        sleep(max(0, inicio + evento.entrega - monotonic()))
        if monotonic() >= inicio + DURACION:
            errores.append("El plazo de 10 minutos venció con envíos pendientes.")
            break
        prefijo = f"{evento.entrega // 60:02d}:{evento.entrega % 60:02d} G{GATEWAY_NODO[evento.codigo]} {evento.codigo}"
        if evento.clase == "omision":
            conteo["omisiones"] += 1
            print(f"{prefijo} | uplink omitido", flush=True)
            continue
        if evento.clase.startswith("ver_"):
            estado = telemetria.consulta(ESTADO_RIO_SQL)["ultimo"]
            print(f"{prefijo} | último estado en PostgreSQL: {estado}", flush=True)
            aceptables = ("PERDIDA",) if evento.clase == "ver_perdida" else ("RECIBIDA", "TARDIA")
            if estado not in aceptables:
                errores.append(f"{prefijo}: estado observado {estado} fuera de {aceptables}.")
            continue

        marca = (base_utc + timedelta(seconds=evento.medida)).isoformat().replace("+00:00", "Z")
        nodo = catalogo[evento.codigo]
        crecida = evento.codigo == "CAN-01" and evento.medida == 240
        invalida = evento.clase == "invalida"
        variables = [] if invalida else telemetria.mediciones(
            evento.codigo, nodo, "crecida" if crecida else "normal", "CAN-01",
        )
        sobre = recibir_en_gateway(evento, nodo, marca, variables)
        paquete = normalizar(sobre)
        if evento.clase != "reentrega":
            previstas.append({"codigo": evento.codigo, "medida": marca, "variables": len(variables)})
        if crecida and evento.clase == "lectura":
            print(f"{prefijo} | muestra LNS {json.dumps(sobre, separators=(',', ':'))}", flush=True)
            print(f"{prefijo} | JSON a Spring {json.dumps(paquete, separators=(',', ':'))}", flush=True)
        esperado = 400 if invalida else 202
        try:
            telemetria.publicar(clave, paquete, esperado=esperado)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            errores.append(f"{prefijo}: {error}")
            print(errores[-1], flush=True)
            continue
        conteo[evento.clase] += 1
        demora = ""
        if evento.clase == "lectura" and evento.entrega > evento.medida:
            demora = f" | demora programada {evento.entrega - evento.medida} s"
        print(f"{prefijo} | FCnt {evento.secuencia} | HTTP {esperado} | {evento.clase}{demora}", flush=True)

    sleep(max(0, inicio + DURACION - monotonic()))
    transcurrido = monotonic() - inicio
    prueba = telemetria.consulta(VERIFICAR_SQL, json.dumps(previstas, separators=(",", ":")))
    print(f"Duración: {transcurrido:.1f} s | fin UTC {datetime.now(timezone.utc).isoformat()}")
    print(f"Programados: 134 | omitidos: {conteo['omisiones']} | aceptados sin reentrega: {conteo['lectura']}")
    print(f"Reentregas HTTP 202: {conteo['reentrega']} | inválidos HTTP 400: {conteo['invalida']}")
    print(f"PostgreSQL {prueba['base']}:{prueba['puerto']} | {prueba['nodos']} nodos | "
          f"{prueba['reportes']} reportes únicos | {prueba['filas']} filas | diferencias: {prueba['diferencias']}")
    aviso = prueba["aviso"]
    print(f"Alertas de caudal alto CAN-01: {aviso['cantidad']} | aviso #{aviso['id']} | entregas: {aviso['entregas']}")
    if (conteo != Counter(lectura=126, omisiones=8, reentrega=1, invalida=1)
            or (prueba["nodos"], prueba["reportes"], prueba["filas"], prueba["diferencias"]) != (24, 126, 642, 0)
            or aviso["cantidad"] != 1):
        errores.append("Los resultados de ingesta, persistencia o alerta difieren de los previstos.")
    if errores:
        raise RuntimeError(" | ".join(errores))
    print("Verificación completa: demora, omisión, pérdida, recuperación, rechazo y reentrega.")


def solicitar(metodo, ruta, *, datos=None, token=None, esperado=200):
    cabeceras = {"Content-Type": "application/json"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    with closing(HTTPConnection("127.0.0.1", 8080, timeout=10)) as conexion:
        conexion.request(metodo, ruta, body=json.dumps(datos) if datos is not None else None, headers=cabeceras)
        respuesta = conexion.getresponse()
        cuerpo = respuesta.read()
    if respuesta.status != esperado:
        raise RuntimeError(f"{metodo} {ruta} devolvió HTTP {respuesta.status}; se esperaba {esperado}.")
    return json.loads(cuerpo) if cuerpo else None


def ingresar(correo, clave, rol):
    respuesta = solicitar("POST", "/api/users/login", datos={"correo": correo, "password": clave})
    if respuesta["user"]["role"] != rol or not respuesta["token"]:
        raise RuntimeError(f"La cuenta {correo} debe tener el rol {rol}.")
    return respuesta["token"]


def agregar_usuarios(lote):
    admin_correo = input("Correo del administrador [admin@viru.pe]: ").strip() or "admin@viru.pe"
    admin = ingresar(admin_correo, getpass("Contraseña del administrador: "), "ADMIN")
    clave_demo = getpass("Contraseña para los tres agricultores de prueba: ")
    if not re.fullmatch(r"(?=.*[A-Z])(?=.*[0-9]).{8,}", clave_demo):
        raise RuntimeError("La contraseña de prueba necesita ocho caracteres, una mayúscula y un número.")
    catalogo = solicitar("GET", "/api/catalogo/riego")
    junta_ids = {junta["nombre"]: junta["id"] for junta in catalogo["juntas"]}
    panel = solicitar("GET", "/api/admin/predios", token=admin)
    canales = {canal["codigo"]: canal["id"] for canal in panel["canales"]}
    agricultores = {agricultor["correo"]: agricultor["id"] for agricultor in panel["agricultores"]}
    predios = {predio["codigo"]: predio for predio in panel["predios"]}
    participantes = (
        ("Ana", "Huacapongo", "CAN-01"),
        ("Bruno", "Huacapongo", "CAN-01"),
        ("Carla", "Choloque", "CAN-05"),
    )
    for numero, (nombre, junta, canal) in enumerate(participantes, start=1):
        predio = f"DEMO-{lote}-{numero:02d}"
        correo = f"tb2.{lote.lower()}.{nombre.lower()}@example.test"
        if predio in predios and predios[predio]["agricultorId"] != agricultores.get(correo):
            raise RuntimeError(f"{predio} ya corresponde a otro agricultor. Usa otro lote.")
        if correo not in agricultores:
            solicitar("POST", "/api/users/register/farmer", esperado=201, datos={
                "nombre": nombre, "apellido": "Demo", "correo": correo,
                "password": clave_demo, "juntaReganteId": junta_ids[junta],
            })
            panel = solicitar("GET", "/api/admin/predios", token=admin)
            agricultores.update((a["correo"], a["id"]) for a in panel["agricultores"])
        usuario = ingresar(correo, clave_demo, "FARMER")
        solicitar("PUT", f"/api/admin/predios/{predio}", token=admin, esperado=204, datos={
            "agricultorId": agricultores[correo], "nombre": f"Parcela de prueba {nombre}",
            "canalIds": [canales[canal]],
        })
        propios = solicitar("GET", "/api/farmer/predios", token=usuario)
        if not any(p["codigo"] == predio and canal in {c["codigo"] for c in p["canales"]}
                   for p in propios["predios"]):
            raise RuntimeError(f"La asignación de {predio} sigue ausente en la cuenta de {nombre}.")
        print(f"{nombre} Demo | {correo} | {junta} | {predio} | {canal} | asignación verificada")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    acciones = parser.add_subparsers(dest="accion", required=True)
    acciones.add_parser("telemetria", help="ejecuta una demostración de 10 minutos por HTTPS")
    usuarios = acciones.add_parser("usuarios", help="registra tres agricultores ficticios y vincula sus predios")
    usuarios.add_argument("--lote", required=True, help="identificador del lote de pruebas")
    args = parser.parse_args()
    try:
        if args.accion == "usuarios":
            lote = args.lote.upper()
            if not re.fullmatch(r"[A-Z0-9]{1,10}", lote):
                parser.error("--lote requiere de uno a diez caracteres alfanuméricos.")
            agregar_usuarios(lote)
        else:
            ejecutar_telemetria()
    except (RuntimeError, ValueError, KeyError, OSError, HTTPException, subprocess.TimeoutExpired) as error:
        print(f"Prueba incompleta: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Prueba interrumpida.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())

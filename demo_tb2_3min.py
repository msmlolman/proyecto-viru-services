"""Simula tres minutos de telemetría con los 24 nodos de Virú."""

import argparse
import json
import re
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from subprocess import TimeoutExpired
from time import monotonic, sleep

import demo_tb2 as demo
import simular_telemetria as telemetria


DURACION = 180
FACTOR = 10
INTERVALOS = {"CAUDALIMETRO_RIO": 300, "CAUDALIMETRO_CANAL": 600, "ESTACION_METEO": 900}
GATEWAY_REPETIDOR = 3
CAMBIOS_ENLACE = {90: "down", 120: "up"}
CAUDALES_EXTREMOS = {"CAN-01": "crecida", "CAN-02": "estiaje"}
RIO_SIN_SENAL = "HID-01"
RECUPERACION_RIO = 150


def planificar(*, estados=False):
    eventos = []
    for codigo in telemetria.NODOS:
        periodo = INTERVALOS[telemetria.TIPO_NODO[codigo]] // FACTOR
        for secuencia, segundo in enumerate(range(0, DURACION, periodo), start=1):
            if estados and codigo == RIO_SIN_SENAL and segundo < RECUPERACION_RIO:
                continue
            eventos.append(demo.Evento(segundo, segundo, codigo, secuencia))
    original = next(e for e in eventos if e.codigo == "CAN-01" and e.medida == 60)
    eventos.append(replace(original, entrega=75, clase="reentrega"))
    eventos.append(demo.Evento(105, 105, "CAN-07", 0, "invalida"))
    return sorted(eventos, key=lambda evento: evento.entrega)


def imprimir_plan(eventos, *, estados=False):
    lecturas = Counter(e.entrega for e in eventos if e.clase == "lectura")
    print("Ventana de 180 s | río 30 s · canal 60 s · meteo 90 s")
    for segundo, cantidad in sorted(lecturas.items()):
        print(f"t={segundo:3d} s | {cantidad} reportes periódicos")
    if estados:
        print(f"HID-01 | sin señal al inicio · vuelve a reportar en t={RECUPERACION_RIO} s")
        print("t= 60 s | CAN-01 caudal alto · CAN-02 caudal bajo · t=120 s | caudales normales")
    print(f"t= 75 s | CAN-01 | G{GATEWAY_REPETIDOR} reenvía el reporte de G2 de t=60 s")
    print("t=105 s | CAN-07 | paquete sin variables")
    print(f"Total: {lecturas.total()} reportes únicos y {len(eventos)} solicitudes HTTP.")


def esperar_sin_senal(nodo):
    limite = monotonic() + nodo["intervalo"] + nodo["tolerancia"] + 120
    print(f"Preparación | {RIO_SIN_SENAL} en silencio hasta que Spring registre la pérdida.", flush=True)
    while telemetria.consulta(demo.ESTADO_RIO_SQL)["ultimo"] != "PERDIDA":
        if monotonic() >= limite:
            raise RuntimeError(f"{RIO_SIN_SENAL} sigue sin registrar PERDIDA. Revisa el monitor de Spring y otras fuentes de telemetría.")
        sleep(5)
    print(f"PostgreSQL | {RIO_SIN_SENAL} PERDIDA | en la web debe aparecer Sin señal.", flush=True)


def ejecutar(eventos, *, enviar=None, cambiar_enlace=None, estados=False):
    catalogo = telemetria.consulta(telemetria.CATALOGO_SQL)
    for codigo in telemetria.NODOS:
        nodo = catalogo.get(codigo)
        tipo = telemetria.TIPO_NODO[codigo]
        if (nodo is None or nodo["tipo"] != tipo or nodo["intervalo"] != INTERVALOS[tipo]
                or not re.fullmatch(r"[0-9a-fA-F]{16}", nodo["dev_eui"] or "")):
            raise RuntimeError(f"Revisa el dispositivo activo, intervalo y DevEUI de {codigo}.")

    clave = telemetria.leer_clave()
    if estados:
        if catalogo["CAN-01"]["alto"] is None or catalogo["CAN-02"]["bajo"] is None:
            raise RuntimeError("Falta el umbral alto simulado de CAN-01 o el bajo de CAN-02. Revisa sdn/umbrales_demo.sql.")
        esperar_sin_senal(catalogo[RIO_SIN_SENAL])

    previstas = []
    original = None
    cambios = CAMBIOS_ENLACE.copy() if cambiar_enlace else {}
    base_utc = datetime.now(timezone.utc)
    inicio = monotonic()
    print(f"Inicio UTC {base_utc.isoformat()}", flush=True)

    for evento in eventos:
        sleep(max(0, inicio + evento.entrega - monotonic()))
        if monotonic() >= inicio + DURACION:
            raise RuntimeError("Se agotaron los 180 s con envíos pendientes.")

        estado = cambios.pop(evento.entrega, None)
        if estado:
            cambiar_enlace(estado)

        repetida = evento.clase == "reentrega"
        gateway = GATEWAY_REPETIDOR if repetida else demo.GATEWAY_NODO[evento.codigo]
        if repetida:
            sobre = deepcopy(original)
            sobre["WirelessMetadata"]["LoRaWAN"]["Gateways"][0]["GatewayEui"] = f"{gateway:016x}"
        else:
            nodo = catalogo[evento.codigo]
            marca = (base_utc + timedelta(seconds=evento.medida)).isoformat().replace("+00:00", "Z")
            escenario = "recuperacion" if evento.medida == 60 else "normal"
            if estados and evento.medida == 60:
                escenario = CAUDALES_EXTREMOS.get(evento.codigo, escenario)
            variables = [] if evento.clase == "invalida" else telemetria.mediciones(
                evento.codigo, nodo, escenario, evento.codigo,
            )
            sobre = demo.recibir_en_gateway(evento, nodo, marca, variables)
            previstas.append({"codigo": evento.codigo, "medida": marca, "variables": len(variables)})
            if evento.codigo == "CAN-01" and evento.medida == 60:
                original = sobre

        paquete = demo.normalizar(sobre)
        marca = paquete["medidoEn"]
        if evento.codigo == "CAN-01" and evento.secuencia == 2:
            print(f"Sobre LNS G{gateway} | {json.dumps(sobre, ensure_ascii=False)}", flush=True)
            print(f"Cuerpo hacia Spring | {json.dumps(paquete, ensure_ascii=False)}", flush=True)

        if repetida:
            antes = telemetria.consulta(telemetria.EVIDENCIA_SQL, marca)["lecturas"].get(evento.codigo, 0)
            if antes != len(paquete["variables"]):
                raise RuntimeError(f"{evento.codigo}: se encontraron {antes} filas antes de la segunda recepción.")

        esperado = 400 if evento.clase == "invalida" else 202
        ruta = ""
        try:
            if enviar:
                ruta = " | " + enviar(gateway, clave, paquete, esperado=esperado)
            else:
                telemetria.publicar(clave, paquete, esperado=esperado)
        except RuntimeError as error:
            raise RuntimeError(f"G{gateway} {evento.codigo} t={evento.entrega} s: {error}") from error
        dato = paquete["variables"][1] if paquete["variables"] else None
        valor = f" | {dato['nombre']} {dato['valor']:g} {dato['unidad']}" if dato else ""
        origen = f"G{gateway} (h{gateway + 4})" if enviar else f"G{gateway} simulado"
        print(f"t={evento.entrega:3d} s | {origen} | {evento.codigo} | FCnt {evento.secuencia} | "
              f"{marca} | HTTP {esperado} | {evento.clase}{valor}{ruta}", flush=True)

        if repetida:
            evidencia = telemetria.consulta(telemetria.EVIDENCIA_SQL, marca)
            despues = evidencia["lecturas"].get(evento.codigo, 0)
            if despues != antes:
                raise RuntimeError(f"{evento.codigo}: la segunda recepción cambió el total de filas a {despues}.")
            print(f"PostgreSQL | CAN-01 | UTC {marca} | antes: {antes} filas | después: {despues} filas | "
                  "un solo reporte", flush=True)
            if estados:
                alertas = Counter((a["codigo"], a["tipo"]) for a in evidencia["alertas"]
                                  if a["codigo"] in CAUDALES_EXTREMOS)
                if alertas != {("CAN-01", "ALERTA_ALTO_CAUDAL"): 1, ("CAN-02", "ALERTA_BAJO_CAUDAL"): 1}:
                    raise RuntimeError(f"PostgreSQL no confirmó una sola alerta por canal en {marca}: {dict(alertas)}.")
                print("PostgreSQL | CAN-01 caudal alto · CAN-02 caudal bajo | una alerta por canal.", flush=True)
                if telemetria.consulta(demo.ESTADO_RIO_SQL)["ultimo"] != "PERDIDA":
                    raise RuntimeError(f"{RIO_SIN_SENAL} dejó de estar sin señal antes de la recuperación programada.")
                print(f"PostgreSQL | {RIO_SIN_SENAL} PERDIDA durante ambas alertas.", flush=True)

        if estados and evento.codigo == RIO_SIN_SENAL:
            recuperado = telemetria.consulta(demo.ESTADO_RIO_SQL)["ultimo"]
            if recuperado not in ("RECIBIDA", "TARDIA"):
                raise RuntimeError(f"{RIO_SIN_SENAL} no recuperó la señal. Estado en PostgreSQL: {recuperado}.")
            print(f"PostgreSQL | {RIO_SIN_SENAL} {recuperado} | señal restablecida.", flush=True)

    sleep(max(0, inicio + DURACION - monotonic()))
    prueba = telemetria.consulta(demo.VERIFICAR_SQL, json.dumps(previstas, separators=(",", ":")))
    reportes = sum(e.clase == "lectura" for e in eventos)
    filas = sum(r["variables"] for r in previstas)
    print(f"PostgreSQL {prueba['base']}:{prueba['puerto']} | {prueba['nodos']} nodos | "
          f"{prueba['reportes']} reportes únicos | {prueba['filas']} filas | diferencias: {prueba['diferencias']}")
    if (prueba["nodos"], prueba["reportes"], prueba["filas"], prueba["diferencias"]) != (
        len(telemetria.NODOS), reportes, filas, 0,
    ):
        raise RuntimeError("PostgreSQL no coincide con las lecturas previstas.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--solo-plan", action="store_true", help="muestra el calendario de envíos")
    parser.add_argument("--estados", action="store_true", help="demuestra pérdida de señal y caudales extremos")
    args = parser.parse_args()
    eventos = planificar(estados=args.estados)
    imprimir_plan(eventos, estados=args.estados)
    if not args.solo_plan:
        try:
            ejecutar(eventos, estados=args.estados)
        except (RuntimeError, ValueError, KeyError, OSError, TimeoutExpired) as error:
            parser.exit(1, f"Prueba incompleta: {error}\n")


if __name__ == "__main__":
    main()

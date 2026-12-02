"""Envía telemetría ficticia a Virú y comprueba su registro en PostgreSQL."""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from time import sleep


DOMINIO = "viru-pc4.brazilsouth.cloudapp.azure.com"
PUERTO_HTTPS = 443
BASE = "riego_viru_pc4"
ENV_SERVICIO = "/etc/viru-pc4.env"
CANALES = tuple(f"CAN-{numero:02}" for numero in range(1, 21))
RIOS = ("HID-01", "HID-02", "HID-03")
NODOS = (*CANALES, *RIOS, "MET-01")
TIPO_NODO = {
    **dict.fromkeys(CANALES, "CAUDALIMETRO_CANAL"),
    **dict.fromkeys(RIOS, "CAUDALIMETRO_RIO"),
    "MET-01": "ESTACION_METEO",
}

CATALOGO_SQL = """
SELECT COALESCE(json_object_agg(d.codigo, json_build_object(
    'dev_eui', d.dev_eui, 'tipo', d.tipo, 'intervalo', d.intervalo_segundos,
    'tolerancia', d.tolerancia_segundos, 'alto', r.umbral_alto_lps,
    'retorno_alto', r.retorno_lps, 'bajo', to_jsonb(r)->'umbral_bajo_lps',
    'retorno_bajo', to_jsonb(r)->'retorno_bajo_lps'
)), '{}'::json)
FROM app_pc4.dispositivo AS d
LEFT JOIN app_pc4.regla_caudal AS r ON r.canal_id = d.id AND r.simulada
WHERE d.activo;
"""

EVIDENCIA_SQL = """
SELECT json_build_object(
    'base', current_database(), 'puerto', current_setting('port'),
    'lecturas', COALESCE((
        SELECT json_object_agg(codigo, filas) FROM (
            SELECT d.codigo, count(*) AS filas
            FROM app_pc4.lectura AS l
            JOIN app_pc4.dispositivo AS d ON d.id = l.dispositivo_id
            WHERE l.simulada AND l.medido_en = :'marca'::timestamptz
            GROUP BY d.codigo
        ) AS tanda
    ), '{}'::json),
    'alertas', COALESCE((
        SELECT json_agg(row_to_json(a)) FROM (
            SELECT d.codigo, m.id, m.tipo, m.caudal_lps, m.umbral_lps,
                   count(e.id) AS entregas
            FROM app_pc4.mensaje AS m
            JOIN app_pc4.dispositivo AS d ON d.id = m.canal_id
            LEFT JOIN app_pc4.entrega AS e ON e.mensaje_id = m.id
            WHERE m.simulada AND m.medido_en = :'marca'::timestamptz
            GROUP BY d.codigo, m.id, m.tipo, m.caudal_lps, m.umbral_lps
        ) AS a
    ), '[]'::json)
);
"""


def consulta(sql, marca=""):
    """Usa el socket local y una transacción de solo lectura."""
    resultado = subprocess.run(
        ["sudo", "-n", "-u", "postgres", "psql", "-XqAt", "-d", BASE,
         "-v", "ON_ERROR_STOP=1", "-v", f"marca={marca}"],
        input=f"BEGIN READ ONLY;\n{sql}\nCOMMIT;\n",
        capture_output=True, text=True, timeout=15,
    )
    if resultado.returncode:
        raise RuntimeError(f"Consulta de PostgreSQL fallida: {resultado.stderr.strip()}")
    return json.loads(resultado.stdout)


def leer_clave():
    resultado = subprocess.run(
        ["sudo", "-n", "sed", "-n", "s/^VIRU_INGEST_API_KEY=//p", ENV_SERVICIO],
        capture_output=True, text=True, timeout=10,
    )
    if resultado.returncode or not resultado.stdout.strip():
        raise RuntimeError("No se pudo leer VIRU_INGEST_API_KEY del servicio. Revisa sudo y el archivo de entorno.")
    valor = resultado.stdout.strip()
    if len(valor) > 1 and valor[0] in "\"'" and valor[-1] == valor[0]:
        valor = valor[1:-1]
    if not valor or any(c in valor for c in "\r\n"):
        raise RuntimeError("VIRU_INGEST_API_KEY debe contener un único valor.")
    return valor


def publicar(clave, paquete, *, esperado=202, destino="127.0.0.1", pid_gateway=None):
    """Llega a Caddy por HTTPS y conserva la verificación del certificado."""
    prefijo = ["mnexec", "-a", str(pid_gateway)] if pid_gateway is not None else []
    resultado = subprocess.run(
        [*prefijo, "curl", "-q", "-sS", "--noproxy", "*", "--max-time", "12",
         "--resolve", f"{DOMINIO}:{PUERTO_HTTPS}:{destino}",
         "--output", "/dev/null", "--write-out", "%{http_code}",
         "--header", "@-", "--data-binary", json.dumps(paquete),
         f"https://{DOMINIO}:{PUERTO_HTTPS}/api/ingest/transacciones"],
        input=f"X-API-Key: {clave}\nContent-Type: application/json\n",
        capture_output=True, text=True, timeout=15,
    )
    if resultado.returncode:
        raise RuntimeError(f"Error HTTPS: {resultado.stderr.strip()}")
    if resultado.stdout != str(esperado):
        raise RuntimeError(f"HTTP {resultado.stdout}. Revisa la API y el journal de viru-pc4.")


def mediciones(codigo, nodo, escenario, canal):
    indice = int(codigo.split("-")[1])
    crecida = escenario == "crecida"
    valores = [("battery_pct", 87 + indice % 9, "%")]
    if codigo == "MET-01":
        valores += [
            ("temperatura", 22.8 if crecida else 26.4, "°C"),
            ("humedad", 94 if crecida else 65, "%"),
            ("precipitacion", 12.5 if crecida else 0, "mm"),
            ("viento", 6.4 if crecida else 2.1, "m/s"),
            ("direccion_viento", 140, "°"),
            ("presion", 1003 if crecida else 1010, "hPa"),
            ("radiacion", 80 if crecida else 420, "W/m2"),
        ]
    else:
        distancia = 1450 + indice * 12
        if codigo in RIOS:
            caudal = 465 + indice * 30 if crecida else 270 + indice * 30
            if crecida:
                distancia -= 360
        else:
            minimo = nodo["retorno_bajo"] or 0
            maximo = nodo["retorno_alto"] if nodo["retorno_alto"] is not None else 100
            muestra = indice + 1 if escenario == "recuperacion" else indice
            fraccion = (2 + muestra % 3) / 6
            caudal = minimo + (maximo - minimo) * fraccion
            if codigo == canal and crecida:
                caudal = nodo["alto"] + 15
                distancia -= 350
            if codigo == canal and escenario == "estiaje":
                caudal = max(0, nodo["bajo"] - 15)
                distancia += 300
        valores += [
            ("caudal", round(caudal, 4), "L/s"), ("distance_mm", distancia, "mm"),
            ("radar_echo_x100", 100, None), ("tilt", 0, None),
        ]
    return [{"nombre": nombre, "valor": valor, "unidad": unidad}
            for nombre, valor, unidad in valores]


def simular(args):
    catalogo = consulta(CATALOGO_SQL)
    for codigo in NODOS:
        nodo = catalogo.get(codigo)
        if (not nodo or nodo["tipo"] != TIPO_NODO[codigo]
                or not re.fullmatch(r"[0-9a-fA-F]{16}", nodo["dev_eui"] or "")):
            raise RuntimeError(f"El catálogo de Azure no tiene un nodo activo y válido para {codigo}.")
    campo = {"crecida": "alto", "estiaje": "bajo"}.get(args.escenario)
    if campo and catalogo[args.canal][campo] is None:
        raise RuntimeError(f"{args.canal} requiere un umbral {campo} para lecturas simuladas.")

    clave = leer_clave()
    marca = datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    esperadas = {}
    print(f"{args.escenario.upper()} | lecturas simuladas | marca UTC {marca}", flush=True)
    print(f"Entrada: HTTPS {PUERTO_HTTPS} en Caddy | POST /api/ingest/transacciones", flush=True)
    for codigo in NODOS:
        if codigo == args.omitir:
            continue
        nodo = catalogo[codigo]
        variables = mediciones(codigo, nodo, args.escenario, args.canal)
        paquete = {"devEui": nodo["dev_eui"], "medidoEn": marca,
                   "simulada": True, "variables": variables}
        try:
            publicar(clave, paquete)
            dato = variables[1]
            print(f"{codigo}  HTTP 202  {dato['nombre']} {dato['valor']:g} {dato['unidad']}", flush=True)
            if args.reentrega and codigo == args.canal:
                publicar(clave, paquete)
                print(f"{codigo}  HTTP 202  reentrega con la misma marca UTC", flush=True)
        except RuntimeError as error:
            raise RuntimeError(f"{codigo}: {error}") from error
        esperadas[codigo] = len(variables)
        sleep(0.15)

    prueba = consulta(EVIDENCIA_SQL, marca)
    leidas = prueba["lecturas"]
    print(f"\nPostgreSQL {prueba['base']} | puerto {prueba['puerto']} | marca UTC {marca}")
    for nombre, codigos in (("Canales", CANALES), ("Río", RIOS), ("Meteorología", ("MET-01",))):
        registros = [leidas[c] for c in codigos if c in leidas]
        print(f"{nombre}: {len(registros)} nodos, {sum(registros)} filas")
    print(f"Total confirmado: {len(leidas)}/{len(esperadas)} nodos enviados, {sum(leidas.values())} filas")
    for alerta in prueba["alertas"]:
        print(f"{alerta['codigo']} | {alerta['tipo']} #{alerta['id']} | "
              f"{alerta['caudal_lps']:g} L/s | umbral {alerta['umbral_lps']:g} L/s | {alerta['entregas']} entregas")
    if not prueba["alertas"]:
        print("Avisos nuevos asociados a la tanda: 0")
    if args.omitir:
        nodo = catalogo[args.omitir]
        print(f"{args.omitir} omitido | intervalo {nodo['intervalo']} s | tolerancia {nodo['tolerancia']} s")
    if leidas != esperadas:
        raise RuntimeError("El recuento por nodo difiere de las variables enviadas en esta tanda.")
    if args.reentrega:
        print(f"Reentrega verificada: {args.canal} conserva {leidas[args.canal]} filas de esa lectura.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("escenario", choices=("normal", "crecida", "estiaje", "recuperacion"))
    parser.add_argument("--canal", choices=CANALES, default="CAN-01", help="canal para el cambio de caudal")
    parser.add_argument("--omitir", choices=NODOS, metavar="NODO", help="deja un nodo fuera de la tanda")
    parser.add_argument("--reentrega", action="store_true", help="repite el paquete del canal seleccionado")
    args = parser.parse_args()
    if args.omitir == args.canal and (args.reentrega or args.escenario in ("crecida", "estiaje")):
        parser.error("El canal elegido para caudal extremo o reentrega debe participar en la tanda.")
    try:
        simular(args)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
        print(f"Simulación interrumpida: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Laboratorio SDN de Virú

El laboratorio usa Mininet, tres switches Open vSwitch y OpenDaylight. Los hosts reproducen los puertos de las tres capas. Caddy sirve el acceso HTTPS, APP devuelve y recibe JSON de prueba y DATOS escucha en 5432. Los servicios simulados se ejecutan en la VM del laboratorio. La aplicación Angular, el backend Spring Boot y PostgreSQL se validan aparte con el despliegue de Virú.

| Host | Función | IP | Switch |
| --- | --- | --- | --- |
| h1 | Cliente | 10.77.0.1 | s1 |
| h2 | Web | 10.77.0.2 | s2 |
| h3 | Aplicación simulada | 10.77.0.3 | s3 |
| h4 | Escucha TCP de datos | 10.77.0.4 | s3 |
| h5–h8 | Gateways Santa Mercedes, Caray, Choloque y San Juan | 10.77.0.5–10.77.0.8 | s1 |

Las reglas de OpenFlow 1.3 permiten CLIENTE → WEB (443), WEB → APP (8080), APP → DATOS (5432) y G1–G4 → APP (8080). Bloquean CLIENTE → APP, además de CLIENTE, WEB y G1–G4 → DATOS. Mininet configura las entradas ARP estáticas. Los flujos usan puertos explícitos y el tráfico restante se descarta. El grupo de conmutación usa s1–s3 para la ingesta y s1–s2–s3 como ruta alterna.

## Arranque en una VM Ubuntu dedicada

En una VM con red de laboratorio, instala los componentes si faltan.

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch python3-requests caddy openssl netcat-openbsd curl
sudo systemctl start openvswitch-switch
```

Arranca `./bin/karaf` desde la distribución de OpenDaylight con el Java requerido por esa versión. Habilita RESTCONF y el complemento OpenFlow en la consola de Karaf.

```text
feature:install odl-restconf-nb
feature:install odl-openflowplugin-flow-services-rest
```

El controlador se conecta en el mismo host. El script consulta primero RESTCONF en 8182 y después la ruta 8181 de versiones anteriores. Usa la cuenta de OpenDaylight del laboratorio y conserva esta consola abierta.

En otra terminal de la VM, desde la raíz del repositorio:

```bash
sudo python3 sdn/viru_sdn.py
```

Introduce la contraseña RESTCONF cuando la solicite. Al abrir la consola de Mininet, la línea inicial debe mostrar `openflow:1`, `openflow:2` y `openflow:3`. El script imprime la ruta de los registros de servicios para diagnosticar errores de arranque.

## Pruebas para la demostración

**1. Transferencia HTTPS y acceso a datos.** En el prompt `mininet>`:

```text
net
h1 curl --noproxy '*' -fsS --max-time 5 --cacert "$VIRU_CERT" https://10.77.0.2/telemetria.json
h3 nc -zv -w 3 10.77.0.4 5432
```

La primera prueba debe devolver un JSON con el canal CAN-01 y 135 L/s. Caddy reenvía al host APP. La segunda verifica que APP abre una conexión TCP en DATOS.

**2. Segmentación.** Demuestra que los mismos servicios rechazan acceso directo desde los orígenes bloqueados. Toma la captura con el tiempo de espera y los contadores de las reglas de descarte.

```text
h1 nc -zv -w 3 10.77.0.3 8080
h1 nc -zv -w 3 10.77.0.4 5432
h2 nc -zv -w 3 10.77.0.4 5432
h5 nc -zv -w 3 10.77.0.4 5432
sh ovs-ofctl -O OpenFlow13 dump-flows s1 | grep 'priority=200'
sh ovs-ofctl -O OpenFlow13 dump-flows s2 | grep 'priority=200'
```

**3. Ingesta y enlace alterno.** Envía el mismo JSON antes y después de bajar el enlace. Registra el HTTP 202 de ambas solicitudes y los contadores de los grupos. Restablece el enlace al terminar.

```text
h5 curl --noproxy '*' -sS --max-time 5 -i -H 'Content-Type: application/json' -d '{"simulada":true,"caudal_lps":135}' http://10.77.0.3:8080/api/ingest/transacciones
link s1 s3 down
h5 curl --noproxy '*' -sS --max-time 5 -i -H 'Content-Type: application/json' -d '{"simulada":true,"caudal_lps":135}' http://10.77.0.3:8080/api/ingest/transacciones
sh ovs-ofctl -O OpenFlow13 dump-group-stats s1
link s1 s3 up
exit
```

**4. QoS opcional.** Inicia con `sudo python3 sdn/viru_sdn.py --qos` para que la ingesta utilice la cola 1 en el puerto de s3 hacia APP. Tras un POST de h5, consulta `sh ovs-ofctl -O OpenFlow13 queue-stats s3 1 1`. Los contadores verifican clasificación. Un resultado sobre rendimiento con congestión requiere una medición adicional.

## Prueba integrada en viru-pc4

Usa dos sesiones SSH del mismo Ubuntu en Azure. En la primera arranca Karaf con las funciones del inicio de esta guía. En la segunda, verifica los servicios y arranca Mininet con el acceso a Caddy.

```bash
hostname
sudo systemctl is-active caddy viru-pc4 postgresql
sudo ss -lnt '( sport = :443 or sport = :8080 or sport = :5432 )'
sudo systemctl start openvswitch-switch
sudo python3 sdn/viru_sdn.py --azure
```

El modo Azure conecta el puerto 5 de s3 a una interfaz temporal del Ubuntu, `h9-eth0` con IP `10.77.0.9`. Caddy debe escuchar en TCP 443 en las interfaces del host. OpenDaylight instala el acceso de G2 a ese puerto sobre las rutas principal y alterna. La solicitud conserva el nombre TLS del Caddy desplegado en Azure. Dentro del Ubuntu, Caddy reenvía la ingesta al Spring Boot de `127.0.0.1:8080` y Spring Boot escribe en el PostgreSQL de `127.0.0.1:5432`. Angular consulta esas lecturas.

En el prompt `mininet>`, ejecuta una línea a la vez.

```text
net
ingesta_azure normal
sh ovs-ofctl -O OpenFlow13 dump-group-stats s1
link s1 s3 down
ingesta_azure crecida
sh ovs-ofctl -O OpenFlow13 dump-group-stats s1
link s1 s3 up
exit
```

`ingesta_azure` origina el POST en h6 (G2), pasa por los switches y envía datos sintéticos de CAN-01 al backend desplegado. Busca el HTTP 202, la marca UTC y el número de filas que PostgreSQL devuelve para esa marca. En el panel de Angular, compara la hora y el caudal de Alayo con la salida de crecida. Para comprobar un aviso en bandeja, prepara antes un agricultor de prueba vinculado a CAN-01 con `demo_tb2.py usuarios --lote A1`.

La primera salida del grupo de s1 usa el enlace directo a s3. La segunda salida pasa por s2. Compara el contador de la segunda salida antes y después de la crecida para demostrar por dónde pasó la lectura que aparece en el panel. OpenFlow gobierna la llegada de G2 a Caddy. Las dos comunicaciones posteriores entre capas usan loopback de Ubuntu.

Al salir de Mininet se retira la interfaz temporal. RESTCONF y OpenFlow operan desde el mismo Ubuntu. Los comandos de esta prueba usan la entrada existente del Caddy en Azure.

### Telemetría en vivo para la exposición

Después de arrancar con `--azure`, usa `net` en `mininet>` para mostrar dónde se conecta cada host. Luego inicia el flujo continuo.

```text
flujo_azure 5
```

La terminal sigue mostrando los enlaces y un reporte simulado de CAN-01 (Alayo) desde G2 aproximadamente cada cinco segundos. Cada envío muestra el caudal, la marca UTC, el HTTP 202 y las filas verificadas en PostgreSQL. La ruta se identifica por el incremento de los contadores OpenFlow de entrada de G2 a Caddy en s3, puerto 4 por s1 y puerto 3 por s2. Los contadores incluyen paquetes TCP de la solicitud HTTPS.

El cuarto envío baja s1–s3 y comienza la crecida simulada. El octavo restablece el enlace y vuelve al caudal normal. CAN-01 necesita un umbral alto simulado para la crecida. Termina con `Ctrl+C` o usa `flujo_azure 5 12` para limitar la prueba a doce reportes. Si la prueba termina durante la caída, el programa vuelve a levantar el enlace.

Para grabar, deja la terminal junto al detalle de Alayo en Angular. Muestra un envío por la ruta directa y otro durante la caída, con el contador de la ruta alterna en aumento. Compara el caudal y la hora de ese reporte con el panel. El flujo continuo prueba un canal por G2 y usa el despliegue real de Virú para servir y guardar la telemetría simulada.

## Evidencias en el informe

En **§11.3 Política SDN y pruebas de red**, agrega una figura para el JSON recibido por HTTPS y el puerto de datos abierto desde APP. Agrega otra para el bloqueo y sus contadores. Incluye conmutación y QoS en anexos si los ejecutas. Las capturas del formulario de sectores y del mapa de Huacapongo se toman desde la web de Virú.

[Instalación de Mininet](https://mininet.org/download/) · [RESTCONF de OpenDaylight](https://docs.opendaylight.org/en/latest/getting-started-guide/installing_opendaylight.html) · [Flujos OpenFlow en OpenDaylight](https://docs.opendaylight.org/projects/openflowplugin/en/latest/users/operation.html)

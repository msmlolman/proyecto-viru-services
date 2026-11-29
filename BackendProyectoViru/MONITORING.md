# Monitoring and messaging

Admin supervises 24 devices (3 river flow meters, 20 channel flow meters, 1 weather station) in near
real time; farmers receive irrigation times and flow alerts sent by the admin.

## Endpoints

| Who | Method and path | Notes |
|---|---|---|
| anyone | `POST /api/users/register/admin`, `/register/farmer`, `POST /api/users/login` | unchanged |
| device | `POST /api/ingest/transacciones` | header `X-API-Key`; returns 202 |
| admin | `GET /api/admin/dispositivos/estado` | snapshot of all active devices |
| admin | `GET /api/admin/stream` | Server-Sent Events, event name `lectura` |
| admin | `POST /api/admin/mensajes` | `HORA_RIEGO`, `ALERTA_BAJO_CAUDAL`, `ALERTA_ALTO_CAUDAL`, `ALERTA_METEOROLOGICA` |
| farmer | `GET /api/farmer/mensajes?soloNoLeidos=false&limite=50` | own inbox |
| farmer | `PATCH /api/farmer/mensajes/{id}/leido` | `id` is the entrega id from the inbox |

```bash
# a device reports (assumed payload, see IngestRequestDTO)
curl -X POST http://localhost:8080/api/ingest/transacciones \
  -H "X-API-Key: $VIRU_INGEST_API_KEY" -H "Content-Type: application/json" \
  -d '{"devEui":"A81758FFFE05B2C1","variables":[{"nombre":"caudal","valor":1.254,"unidad":"m3/s"}]}'

# admin sends an irrigation time to one junta
curl -X POST http://localhost:8080/api/admin/mensajes \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"tipo":"HORA_RIEGO","alcance":"JUNTA","juntaReganteId":3,"riegoEn":"2026-11-21T11:00:00Z"}'

# admin sends a low-flow alert to a whole region
curl -X POST http://localhost:8080/api/admin/mensajes \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"tipo":"ALERTA_BAJO_CAUDAL","alcance":"REGION","regionId":1,"nota":"Canal 7 por debajo del minimo"}'
```

## Assumptions to verify

1. The operational region uses `region` (`id`, `nombre`) and `junta_regante.region_id`.
2. `dispositivo.tipo` holds `CAUDALIMETRO_RIO`, `CAUDALIMETRO_CANAL` or `ESTACION_METEO`.
3. `transaccion.recibido_nube_en` and `guardado_bd_en` are nullable (the SQL script makes them so).
4. The device payload (`IngestRequestDTO`) is a guess; adjust it to what the devices really send.
5. The browser `EventSource` cannot send an `Authorization` header: use a fetch-based SSE client.

## How the transaction slots work

- Each `transaccion` row is one expected check-in: `esperado_en`, `limite_en`
  (= `esperado_en` + the device's tolerance), `estado`.
- A message before `limite_en` closes the oldest pending slot as `RECIBIDA`, after it as `TARDIA`;
  the next slot is created one `intervalo_segundos` later.
- `TransmisionMonitorJob` runs every minute: pending slots past `limite_en` become `PERDIDA`, and every
  active device always has a pending slot. A device whose last finished slot is `PERDIDA` shows as
  `SIN_SENAL` on the dashboard.
- The same message delivered twice is ignored (same device + `medidoEn`); a unique index backs this up.

## Known limits

- The live stream keeps connections in memory: one server instance only.
- After a long downtime, missed slots are not back-filled; the schedule restarts.
- No rate limiting or push / SMS delivery to farmers.

## Predios y alertas de caudal en TB2

1. En PostgreSQL, toma un respaldo de la base de PC4 y aplica `sql/002_predios_y_alertas.sql` con el rol dueño. La migración usa el esquema existente `app_pc4`. Conserva los avisos, cuentas y lecturas previos.
2. Instala el nuevo JAR de Spring Boot. En la web, abre **Predios y canales** con una cuenta administradora. Registra el código y nombre de cada predio, su agricultor y sus canales según el padrón. El catálogo toma los nombres del plano PCG-01.
3. Para la demo, aplica también `sql/demo_series_tb2.sql` con el rol dueño en la base de laboratorio. Carga doce muestras por dispositivo y deja el historial disponible al volver a abrir el panel. La importación histórica no genera alertas.
4. Envía una lectura por la API de ingesta con `simulada: true` y una variable `caudal` en `L/s`. Para el laboratorio, los canales entran en alerta en **120 L/s** y vuelven al estado normal en **105 L/s o menos**. Una lectura de 135 L/s genera un aviso para los agricultores asignados al canal. Una lectura siguiente de 150 L/s mantiene el aviso existente. Una lectura de 100 L/s cierra el episodio, y una nueva lectura de 135 L/s abre otro.

La API también acepta caudal en `m3/s` y `m³/s`. `distance_mm` representa distancia al agua. Las reglas de campo se configuran por canal con `simulada = false` y valores validados para ese sitio.

| Ruta | Acceso y función |
|---|---|
| `GET /api/catalogo/riego` | Catálogo de juntas y regiones para registro y avisos. |
| `GET /api/admin/predios` | Agricultores, predios y canales disponibles para asignación. |
| `PUT /api/admin/predios/{codigo}` | Crea o actualiza un predio con `agricultorId`, `nombre` y `canalIds`. |
| `GET /api/admin/dispositivos/{id}/historial` | Historial ordenado del dispositivo. |
| `GET /api/farmer/predios` | Devuelve únicamente los predios y canales del agricultor autenticado. |

### Correo

La alerta y sus entregas se guardan en la transacción de ingesta. Un proceso de Spring lee la cola persistente `correo_alerta` después de confirmar esa transacción. Cada envío se registra por entrega y admite hasta cuatro intentos. Los avisos automáticos de laboratorio usan un buzón de prueba. Los avisos de campo se dirigen al correo de la cuenta asignada al predio.

Configura estas variables en el archivo de entorno del servicio de Azure.

```dotenv
VIRU_CORREO_HABILITADO=true
VIRU_CORREO_REMITENTE=correo-autorizado-del-proveedor
VIRU_CORREO_DESTINO_PRUEBA=tu-buzon-de-prueba
VIRU_SMTP_HOST=servidor-smtp
VIRU_SMTP_PORT=587
VIRU_SMTP_USUARIO=usuario-smtp
VIRU_SMTP_CLAVE=clave-smtp
```

Conserva la autenticación y STARTTLS para el proveedor de Azure. La aplicación arranca con correo desactivado por defecto. Activa el envío al iniciar el servicio con las variables anteriores. En modo de laboratorio, un mensaje simulado sin buzón de prueba se registra como omitido.

El envío usa `JavaMailSender` y `SimpleMailMessage`, siguiendo el servicio de correo de Yachani. [Código de referencia](https://github.com/KeniChris/Yachani-api/blob/main/src/main/java/com/yachaniapi/usuario/service/CorreoService.java)

## Demanda hídrica por sector

La migración 004 amplía el esquema app_pc4 después de la 003. Los sectores de riego guardan una estación meteorológica y un sensor en cabecera. El cálculo usa los parámetros mensuales del sector. Los resultados y sus entradas meteorológicas quedan guardados por sector, fecha y origen.

### 1. Actualizar PostgreSQL en VirtualBox

Abre la VM **Viru-PC3-Dato** y entra desde Git Bash con `ssh -p 2222 keni@127.0.0.1`. En esa sesión, clona el backend y comprueba la migración anterior.

```bash
git clone -b tb2/cierre-demanda --single-branch https://github.com/msmlolman/proyecto-viru-services.git "$HOME/viru-cierre-backend"
cd "$HOME/viru-cierre-backend/BackendProyectoViru"
sudo -u postgres psql -X -At -d riego_viru_pc4 -c "SELECT to_regclass('app_pc4.regla_caudal') IS NOT NULL, EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='app_pc4' AND table_name='regla_caudal' AND column_name='en_alerta_baja');"
```

La salida `t|t` confirma que ya se aplicó la 003. Toma el respaldo lógico antes de aplicar migraciones. El último comando debe mostrar el archivo guardado.

```bash
viru_respaldo="$HOME/riego_viru_pc4-antes-tb2-$(date -u +%Y%m%dT%H%M%SZ).dump"
(umask 077; sudo -u postgres pg_dump -Fc riego_viru_pc4 > "$viru_respaldo") &&
test -s "$viru_respaldo" && ls -lh "$viru_respaldo"
```

Si la comprobación anterior dio `f|f`, aplica 002 y 003 con este bloque. Si dio `t|f`, ejecuta solo la segunda línea. Si dio `t|t`, pasa a la 004.

```bash
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d riego_viru_pc4 < sql/002_predios_y_alertas.sql &&
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d riego_viru_pc4 < sql/003_mapa_y_alertas.sql
```

Con el respaldo y la 003 comprobados, aplica la migración nueva y carga la demostración. La serie agrega historial sintético al catálogo de laboratorio.

```bash
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d riego_viru_pc4 < sql/004_demanda_hidrica.sql &&
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d riego_viru_pc4 < sql/demo_demanda_tb2.sql &&
sudo -u postgres psql -X -v ON_ERROR_STOP=1 -d riego_viru_pc4 < sql/demo_series_tb2.sql
```

Si Azure perdió el acceso a PostgreSQL, abre el túnel inverso desde la VM local. Deja esta sesión abierta durante el despliegue y la demostración.

```bash
ssh -NT -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -i ~/.ssh/viru_pc4_azure -R 127.0.0.1:15432:127.0.0.1:5432 azureuser@viru-pc4.brazilsouth.cloudapp.azure.com
```

### 2. Actualizar Spring Boot en Azure

En otro Git Bash de Windows, abre la sesión de Azure.

```bash
ssh -i "$HOME/Downloads/viru-pc4-ssh.pem" azureuser@viru-pc4.brazilsouth.cloudapp.azure.com
```

En Azure, confirma primero que PostgreSQL acepta conexiones por `15432`. Luego compila y reemplaza el JAR del servicio. El servicio lee las credenciales desde su archivo de entorno.

```bash
(
  set -e
  pg_isready -h 127.0.0.1 -p 15432 -d riego_viru_pc4 -U viru_pc4_app
  git clone -b tb2/cierre-demanda --single-branch https://github.com/msmlolman/proyecto-viru-services.git "$HOME/viru-cierre-backend"
  cd "$HOME/viru-cierre-backend/BackendProyectoViru"
  mvn clean package
  sudo cp -p /opt/viru/backend.jar "/opt/viru/backend-antes-tb2-$(date -u +%Y%m%dT%H%M%SZ).jar"
  sudo install -m 644 target/BackendProyectoViru-1.0-SNAPSHOT.jar /opt/viru/backend.jar.nuevo
  sudo mv /opt/viru/backend.jar.nuevo /opt/viru/backend.jar
  sudo systemctl restart viru-pc4
)
```

Espera el arranque y consulta la API interna. Ante un fallo, revisa `sudo journalctl -u viru-pc4 -n 45 --no-pager`.

```bash
curl -fsS --retry 12 --retry-delay 3 --retry-connrefused http://127.0.0.1:8080/api/catalogo/riego
```

### 3. Publicar Angular con Caddy

En Git Bash de **Windows**, compila Angular y sube el resultado.

```bash
(
  set -e
  git clone -b tb2/cierre-demanda --single-branch https://github.com/skyluw/proyecto-viru-frontend.git "$HOME/viru-cierre-frontend"
  cd "$HOME/viru-cierre-frontend"
  npm ci
  npm run build
  test -s dist/viru-frontend/browser/index.html
  tar -czf "$HOME/viru-cierre-web.tar.gz" -C dist/viru-frontend/browser .
  scp -i "$HOME/Downloads/viru-pc4-ssh.pem" "$HOME/viru-cierre-web.tar.gz" azureuser@viru-pc4.brazilsouth.cloudapp.azure.com:
)
```

De vuelta en la sesión de Azure, publica el HTML y los recursos estáticos.

```bash
(
  set -e
  viru_web=$(mktemp -d)
  tar -xzf "$HOME/viru-cierre-web.tar.gz" -C "$viru_web"
  test -s "$viru_web/index.html"
  sudo install -d -m 755 /var/www/viru-tb2
  find "$viru_web" -mindepth 1 -maxdepth 1 ! -name index.html -exec sudo cp -R -t /var/www/viru-tb2 -- {} +
  sudo install -m 644 "$viru_web/index.html" /var/www/viru-tb2/.index-tb2
  sudo mv /var/www/viru-tb2/.index-tb2 /var/www/viru-tb2/index.html
)
```

Comprueba el bloque de `viru-pc4` en `/etc/caddy/Caddyfile`. Si aún tiene solo el proxy de PC4, edita ese bloque con `sudo nano /etc/caddy/Caddyfile` y usa:

```caddyfile
viru-pc4.brazilsouth.cloudapp.azure.com {
    handle /api/* {
        reverse_proxy 127.0.0.1:8080
    }
    handle {
        root * /var/www/viru-tb2
        try_files {path} /index.html
        file_server
    }
}
```

```bash
sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
curl -fsS -o /dev/null -w 'Web HTTPS: %{http_code}\n' https://viru-pc4.brazilsouth.cloudapp.azure.com/login
curl -fsS https://viru-pc4.brazilsouth.cloudapp.azure.com/api/catalogo/riego
```

El código de la web debe ser 200 y la consulta de catálogo debe devolver JSON. [Configuración de SPA y API en Caddy](https://caddyserver.com/docs/caddyfile/patterns#single-page-apps-spas)

Si retomas un paso con el repositorio ya clonado, entra a la carpeta indicada y ejecuta `git pull --ff-only` antes de seguir. Hazlo tanto en Azure como en la VM local cuando corresponda.

### Demostración

1. Inicia sesión con una cuenta de administrador y abre **Sectores** desde el mapa.
2. Selecciona **Huacapongo**. El escenario utiliza **MET-01** y **CAN-09**, el área activa del mes, 12 valores de Kc y eficiencia de 42,75 %.
3. En **Demanda diaria**, elige **2026-11-15** y pulsa **Calcular**. El script carga 96 intervalos sintéticos de 15 minutos para esa fecha de Lima. Puedes indicar otra fecha cerrada al ejecutar el script con **-v fecha=AAAA-MM-DD**.
4. Pulsa **Volver al mapa** y selecciona **CAN-09**. Verás arriba el caudal requerido con su fecha y debajo la última medición de la cabecera. El escenario marca ambas fuentes como simuladas.

Para reproducirlo en Postman con JWT de administrador:

| Acción | Ruta |
| --- | --- |
| Ver sectores | GET /api/admin/sectores |
| Crear sector | POST /api/admin/sectores |
| Guardar configuración | POST /api/admin/sectores/{id}/configuracion |
| Calcular | POST /api/admin/sectores/{id}/calcular-manual?fecha=2026-11-15&simulada=true |
| Consultar resultado | GET /api/admin/sectores/{id}/caudal?fecha=2026-11-15&simulada=true |
| Consultar referencias del mapa | GET /api/admin/sectores/caudales-recientes |

### Convenciones del cálculo

- El día se delimita en America/Lima. Cada intervalo aporta temperatura en °C, humedad en %, radiación media del intervalo en W/m², viento a 2 m en m/s y precipitación del intervalo en mm. La radiación se integra en MJ/m² por día antes del cálculo de ETo. La precipitación acumulada se usa como aproximación del aporte efectivo en la demostración.
- ETc = ETo × Kc. La lámina neta se limita a cero. Un mm sobre una hectárea equivale a 10 m³. El volumen bruto se divide entre 3,6 × horas de riego para obtener L/s en una jornada.
- El Excel usa totales mensuales. Con los valores de noviembre de Huacapongo, el test reproduce **258,2365 L/s** y **669 349,12 m³ en 30 días**. La demo en la web usa un día de telemetría sintética y los parámetros agronómicos de ese mes.
- La API devuelve HTTP 422 cuando el día está abierto, el sector está incompleto o faltan intervalos. El proceso de las 00:05 en Lima revisa el día anterior con lecturas de campo. El escenario inicial usa coordenadas meteorológicas ilustrativas y se restringe a simulación.

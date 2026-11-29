\set ON_ERROR_STOP on
\if :{?fecha}
\else
    \set fecha '2026-11-15'
\endif
BEGIN;
SET LOCAL search_path = app_pc4, public;

-- Áreas activas y Kc de la hoja Huacapongo, filas 29 y 31. Eficiencia E39, horas fila 56.
-- La localización de MET-01 en este escenario es ilustrativa. El sector se limita a simulación.
INSERT INTO sector (nombre, eficiencia_riego, horas_riego_diarias, area_total_ha, areas_mensuales_ha,
                    kc_ponderado_meses, estacion_id, cabecera_id, latitud_meteo, altitud_meteo_m, solo_simulacion)
SELECT 'Huacapongo', 0.4275, 24, 373,
       '[373,373,348,340,336,347,373,373,373,347,348,373]'::jsonb,
       '[0.9052815013404825,0.8676407506702413,0.799109195402299,0.7808823529411765,0.5726190476190476,0.6281844380403458,0.6559517426273459,0.7440750670241286,0.7407774798927614,0.7214121037463977,0.760028735632184,0.8182573726541555]'::jsonb,
       estacion.id, cabecera.id, -8.4, 100, true
FROM dispositivo estacion CROSS JOIN dispositivo cabecera
WHERE estacion.codigo = 'MET-01' AND cabecera.codigo = 'CAN-09'
  AND estacion.activo AND cabecera.activo
ON CONFLICT (nombre) DO NOTHING;

CREATE TEMP TABLE demanda_tb2_muestras ON COMMIT DROP AS
SELECT d.id AS dispositivo_id, d.tolerancia_segundos,
       (:'fecha'::date::timestamp AT TIME ZONE 'America/Lima') + paso.n * interval '15 minutes' AS instante,
       paso.n
FROM dispositivo d
CROSS JOIN generate_series(0, 95) AS paso(n)
WHERE d.codigo = 'MET-01' AND d.activo AND d.intervalo_segundos = 900;

DO $$
BEGIN
    IF (SELECT count(*) FROM demanda_tb2_muestras) <> 96 THEN
        RAISE EXCEPTION 'El escenario requiere MET-01 activa con intervalo de 900 segundos';
    END IF;
    IF NOT EXISTS (SELECT FROM sector WHERE nombre = 'Huacapongo' AND solo_simulacion) THEN
        RAISE EXCEPTION 'El nombre Huacapongo ya pertenece a un sector ajeno a este escenario';
    END IF;
END;
$$;

WITH recibidas AS (
    INSERT INTO transaccion (dispositivo_id, esperado_en, limite_en, estado, recibido_nube_en, guardado_bd_en)
    SELECT dispositivo_id, instante, instante + tolerancia_segundos * interval '1 second',
           'RECIBIDA', instante, now()
    FROM demanda_tb2_muestras
    ON CONFLICT DO NOTHING
    RETURNING id, dispositivo_id, esperado_en
)
INSERT INTO lectura (transaccion_id, dispositivo_id, variable, valor, unidad, medido_en, simulada)
SELECT t.id, m.dispositivo_id, clim.nombre, clim.valor, clim.unidad, m.instante, true
FROM recibidas t JOIN demanda_tb2_muestras m
  ON m.dispositivo_id = t.dispositivo_id AND m.instante = t.esperado_en
CROSS JOIN LATERAL (
    VALUES
    ('temperatura', 22 + 5 * sin((m.n - 30) * pi() / 48), '°C'),
    ('humedad', 67 - 14 * sin((m.n - 30) * pi() / 48), '%'),
    ('viento', 1.6 + 0.4 * sin((m.n - 30) * pi() / 48), 'm/s'),
    ('radiacion', CASE WHEN m.n BETWEEN 24 AND 72 THEN 690 * sin((m.n - 24) * pi() / 48) ELSE 0 END, 'W/m2'),
    ('precipitacion', CASE WHEN m.n = 20 THEN 0.3 ELSE 0 END, 'mm')
) AS clim(nombre, valor, unidad)
ON CONFLICT DO NOTHING;

DO $$
BEGIN
    IF (SELECT count(*) FROM demanda_tb2_muestras m JOIN lectura l
           ON l.dispositivo_id = m.dispositivo_id AND l.medido_en = m.instante
         WHERE l.simulada AND l.variable IN ('temperatura','humedad','viento','radiacion','precipitacion')) <> 480 THEN
        RAISE EXCEPTION 'Ya hay lecturas incompatibles para esa fecha. Indica otra con -v fecha=AAAA-MM-DD';
    END IF;
END;
$$;

SELECT s.id, s.nombre, :'fecha'::date AS fecha_simulada,
       (SELECT count(*) FROM demanda_tb2_muestras) AS intervalos_meteorologicos
FROM sector s WHERE s.nombre = 'Huacapongo';
COMMIT;

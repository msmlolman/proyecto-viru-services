\set ON_ERROR_STOP on
BEGIN;

INSERT INTO app_pc4.regla_caudal AS regla (
    canal_id, simulada, umbral_alto_lps, retorno_lps, umbral_bajo_lps, retorno_bajo_lps
)
SELECT dispositivo.id, true, 120, 105,
       CASE WHEN dispositivo.codigo = 'CAN-02' THEN 35 END,
       CASE WHEN dispositivo.codigo = 'CAN-02' THEN 45 END
FROM app_pc4.dispositivo AS dispositivo
JOIN app_pc4.canal AS canal ON canal.dispositivo_id = dispositivo.id
WHERE dispositivo.codigo IN ('CAN-01', 'CAN-02') AND dispositivo.activo
ON CONFLICT (canal_id, simulada) DO UPDATE
SET umbral_bajo_lps = EXCLUDED.umbral_bajo_lps,
    retorno_bajo_lps = EXCLUDED.retorno_bajo_lps
WHERE EXCLUDED.umbral_bajo_lps IS NOT NULL
  AND regla.umbral_bajo_lps IS NULL AND regla.retorno_lps >= EXCLUDED.retorno_bajo_lps;

SELECT dispositivo.codigo, regla.umbral_alto_lps, regla.umbral_bajo_lps, regla.retorno_bajo_lps
FROM app_pc4.regla_caudal AS regla
JOIN app_pc4.dispositivo AS dispositivo ON dispositivo.id = regla.canal_id
WHERE regla.simulada AND dispositivo.codigo IN ('CAN-01', 'CAN-02')
ORDER BY dispositivo.codigo;

COMMIT;

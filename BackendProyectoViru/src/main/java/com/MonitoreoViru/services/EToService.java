package com.MonitoreoViru.services;

import com.MonitoreoViru.calculation.EToCalculator;
import com.MonitoreoViru.dto.DailyWeatherSummaryDTO;
import com.MonitoreoViru.exceptions.DatosMeteorologicosInsuficientesException;
import com.MonitoreoViru.models.Sector;
import com.MonitoreoViru.repository.LecturaRepository;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.EnumMap;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

@Service
public class EToService {
    public static final ZoneId LIMA = ZoneId.of("America/Lima");

    public record Resultado(double etoMm, double precipitacionMm, Map<String, Object> parametros) {}

    private enum Variable {
        TEMPERATURA, HUMEDAD, VIENTO, RADIACION, PRECIPITACION;

        static Variable de(String nombre) {
            return switch (nombre.toLowerCase(Locale.ROOT)) {
                case "temperatura" -> TEMPERATURA;
                case "humedad" -> HUMEDAD;
                case "viento" -> VIENTO;
                case "radiacion" -> RADIACION;
                case "precipitacion", "lluvia" -> PRECIPITACION;
                default -> null;
            };
        }

        boolean valida(String unidad, double valor) {
            String u = unidad == null ? "" : unidad.trim().toLowerCase(Locale.ROOT);
            if (!Double.isFinite(valor)) return false;
            return switch (this) {
                case TEMPERATURA -> (u.equals("c") || u.equals("°c")) && valor >= -80 && valor <= 75;
                case HUMEDAD -> u.equals("%") && valor >= 0 && valor <= 100;
                case VIENTO -> u.equals("m/s") && valor >= 0;
                case RADIACION -> (u.equals("w/m2") || u.equals("w/m²")) && valor >= 0;
                case PRECIPITACION -> u.equals("mm") && valor >= 0;
            };
        }
    }

    private final LecturaRepository lecturas;
    private final EToCalculator calculator;

    public EToService(LecturaRepository lecturas, EToCalculator calculator) {
        this.lecturas = lecturas;
        this.calculator = calculator;
    }

    Resultado calcular(Sector sector, LocalDate fecha, boolean simulada) {
        Instant inicio = fecha.atStartOfDay(LIMA).toInstant();
        Instant fin = fecha.plusDays(1).atStartOfDay(LIMA).toInstant();
        int intervalo = sector.getEstacion().getIntervaloSegundos();
        long segundos = Duration.between(inicio, fin).getSeconds();
        if (intervalo <= 0 || segundos % intervalo != 0) {
            throw new IllegalArgumentException("El intervalo de la estación debe dividir el día completo.");
        }
        int esperadas = Math.toIntExact(segundos / intervalo);
        Map<Long, EnumMap<Variable, Double>> muestras = new HashMap<>();
        for (var lectura : lecturas.paraEto(sector.getEstacion().getId(), inicio, fin, simulada)) {
            Variable variable = Variable.de(lectura.getVariable());
            if (variable == null) continue;
            double valor = lectura.getValor().doubleValue();
            long posicion = Duration.between(inicio, lectura.getMedidoEn()).toSeconds() / intervalo;
            var muestra = muestras.computeIfAbsent(posicion, key -> new EnumMap<>(Variable.class));
            if (!variable.valida(lectura.getUnidad(), valor) || muestra.putIfAbsent(variable, valor) != null) {
                throw new DatosMeteorologicosInsuficientesException(
                        "La estación reportó unidades inválidas o valores repetidos en un intervalo.");
            }
        }

        int completas = (int) muestras.values().stream().filter(m -> m.size() == Variable.values().length).count();
        if (completas != esperadas) {
            throw new DatosMeteorologicosInsuficientesException(
                    "Telemetría insuficiente para " + fecha + ": " + completas + " de " + esperadas
                            + " intervalos completos.");
        }

        var valores = muestras.values();
        var temperaturas = valores.stream().mapToDouble(m -> m.get(Variable.TEMPERATURA)).summaryStatistics();
        double humedad = valores.stream().mapToDouble(m -> m.get(Variable.HUMEDAD)).average().orElseThrow();
        double viento = valores.stream().mapToDouble(m -> m.get(Variable.VIENTO)).average().orElseThrow();
        double radiacion = valores.stream().mapToDouble(m -> m.get(Variable.RADIACION)).sum()
                * intervalo / 1_000_000.0;
        double precipitacion = valores.stream().mapToDouble(m -> m.get(Variable.PRECIPITACION)).sum();

        var resumen = new DailyWeatherSummaryDTO(BigDecimal.valueOf(temperaturas.getMax()),
                BigDecimal.valueOf(temperaturas.getMin()), BigDecimal.valueOf(temperaturas.getAverage()),
                BigDecimal.valueOf(humedad), BigDecimal.valueOf(viento), BigDecimal.valueOf(radiacion));
        double eto = calculator.calculateETo(resumen, sector.getLatitudMeteo(), sector.getAltitudMeteoM(),
                fecha.getDayOfYear());
        return new Resultado(eto, precipitacion, Map.of(
                "tmax", temperaturas.getMax(), "tmin", temperaturas.getMin(),
                "tmedia", temperaturas.getAverage(), "humedad", humedad, "viento2m", viento,
                "radiacionMjM2Dia", radiacion, "precipitacionMm", precipitacion, "muestras", completas,
                "latitud", sector.getLatitudMeteo(), "altitudM", sector.getAltitudMeteoM()));
    }
}

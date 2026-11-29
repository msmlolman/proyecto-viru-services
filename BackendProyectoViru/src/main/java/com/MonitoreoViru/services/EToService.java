package com.MonitoreoViru.services;

import com.MonitoreoViru.calculation.EToCalculator;
import com.MonitoreoViru.dto.DailyWeatherSummaryDTO;
import com.MonitoreoViru.models.EToDiario;
import com.MonitoreoViru.models.Lectura;
import com.MonitoreoViru.models.TipoDispositivo;
import com.MonitoreoViru.repository.EToDiarioRepository;
import com.MonitoreoViru.repository.LecturaRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Optional;

@Service
public class EToService {

    private final LecturaRepository lecturaRepository;
    private final EToDiarioRepository etoRepository;
    private final EToCalculator calculator;

    // Configuration (can be moved to application.properties)
    private final ZoneId farmZone = ZoneId.of("America/Bogota");
    private final double latitude = 2.4448;

    public EToService(LecturaRepository lecturaRepository, EToDiarioRepository etoRepository, EToCalculator calculator) {
        this.lecturaRepository = lecturaRepository;
        this.etoRepository = etoRepository;
        this.calculator = calculator;
    }

    @Transactional
    public void calculateDailyETo(LocalDate date, boolean isExact) {
        // 1. Calculate start and end of day in UTC based on farm timezone
        Instant start = date.atStartOfDay(farmZone).toInstant();
        Instant end = date.plusDays(1).atStartOfDay(farmZone).toInstant();

        // 2. Fetch readings
        List<Lectura> lecturas = lecturaRepository.findByTipoAndMedidoEnBetween(
                TipoDispositivo.ESTACION_METEO, start, end);

        if (lecturas.isEmpty()) {
            return; // No data to process
        }

        // 3. Extract and aggregate data (assuming standard variable names)
        Optional<BigDecimal> tmax = extractMax(lecturas, "temperatura");
        Optional<BigDecimal> tmin = extractMin(lecturas, "temperatura");
        Optional<BigDecimal> tmean = extractAvg(lecturas, "temperatura");
        Optional<BigDecimal> rhMean = extractAvg(lecturas, "humedad");
        Optional<BigDecimal> windMean = extractAvg(lecturas, "viento");

        // Radiation is special: we need to integrate W/m2 to MJ/m2/day.
        // If the station sends radiation in W/m2 at regular intervals (e.g., every 15 mins),
        // we can sum the values and multiply by the interval in seconds, then divide by 1,000,000.
        // For simplicity here, I assume the station sends MJ/m2 directly, or we do a simple average * 0.0864.
        Optional<BigDecimal> radSum = extractSum(lecturas, "radiacion");

        if (tmax.isEmpty() || tmin.isEmpty() || tmean.isEmpty() || rhMean.isEmpty() || windMean.isEmpty() || radSum.isEmpty()) {
            return; // Incomplete data for the day
        }

        DailyWeatherSummaryDTO summary = new DailyWeatherSummaryDTO(
                tmax.get(), tmin.get(), tmean.get(), rhMean.get(), windMean.get(), radSum.get()
        );

        // 4. Calculate ETo
        double etoMm = calculator.calculateETo(summary, latitude, date.getDayOfYear());

        // 5. Save or update
        String type = isExact ? "EXACT" : "PROJECTED";
        EToDiario etoDiario = etoRepository.findByFechaAndTipo(date, type)
                .orElseGet(() -> new EToDiario(date, type, 0.0, "{}"));

        etoDiario.setEtoMm(etoMm);
        // Optional: serialize the summary to JSON and save in parametrosJson
        etoDiario.setParametrosJson("{\"tmax\":" + tmax.get() + ",\"tmin\":" + tmin.get() + ",\"rad\":" + radSum.get() + "}");

        etoRepository.save(etoDiario);
    }

    public Double obtenerEtoDeFecha(LocalDate fecha) {
        // Buscamos el cálculo EXACTO de esa fecha en la base de datos
        return etoRepository.findByFechaAndTipo(fecha, "EXACT")
                .map(EToDiario::getEtoMm)
                .orElse(0.0); // Si no hay datos, devolvemos 0
    }

    public Double obtenerPrecipitacionDeFecha(LocalDate fecha) {
        Instant start = fecha.atStartOfDay(ZoneId.of("America/Bogota")).toInstant();
        Instant end = fecha.plusDays(1).atStartOfDay(ZoneId.of("America/Bogota")).toInstant();

        List<Lectura> lecturas = lecturaRepository.findByTipoAndMedidoEnBetween(
                TipoDispositivo.ESTACION_METEO, start, end);

        // Sumamos toda la lluvia caída en el día
        return lecturas.stream()
                .filter(l -> l.getVariable().equalsIgnoreCase("precipitacion") || l.getVariable().equalsIgnoreCase("lluvia"))
                .map(Lectura::getValor)
                .reduce(BigDecimal.ZERO, BigDecimal::add)
                .doubleValue();
    }


    // Helpers
    private Optional<BigDecimal> extractMax(List<Lectura> lecturas, String varName) {
        return lecturas.stream().filter(l -> l.getVariable().equalsIgnoreCase(varName))
                .map(Lectura::getValor).max(BigDecimal::compareTo);
    }

    private Optional<BigDecimal> extractMin(List<Lectura> lecturas, String varName) {
        return lecturas.stream().filter(l -> l.getVariable().equalsIgnoreCase(varName))
                .map(Lectura::getValor).min(BigDecimal::compareTo);
    }

    private Optional<BigDecimal> extractAvg(List<Lectura> lecturas, String varName) {
        List<BigDecimal> vals = lecturas.stream().filter(l -> l.getVariable().equalsIgnoreCase(varName))
                .map(Lectura::getValor).toList();
        if (vals.isEmpty()) return Optional.empty();
        BigDecimal sum = vals.stream().reduce(BigDecimal.ZERO, BigDecimal::add);
        return Optional.of(sum.divide(BigDecimal.valueOf(vals.size()), 4, RoundingMode.HALF_UP));
    }

    private Optional<BigDecimal> extractSum(List<Lectura> lecturas, String varName) {
        List<BigDecimal> vals = lecturas.stream().filter(l -> l.getVariable().equalsIgnoreCase(varName))
                .map(Lectura::getValor).toList();
        if (vals.isEmpty()) return Optional.empty();
        return Optional.of(vals.stream().reduce(BigDecimal.ZERO, BigDecimal::add));
    }

}

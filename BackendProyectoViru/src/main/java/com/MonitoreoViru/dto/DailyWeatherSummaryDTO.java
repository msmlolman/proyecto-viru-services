package com.MonitoreoViru.dto;

import java.math.BigDecimal;

public record DailyWeatherSummaryDTO(
        BigDecimal tmax,
        BigDecimal tmin,
        BigDecimal tmean,
        BigDecimal rhMean,
        BigDecimal windSpeed2m,
        BigDecimal radiationMJ // Total MJ/m2/day
) {}

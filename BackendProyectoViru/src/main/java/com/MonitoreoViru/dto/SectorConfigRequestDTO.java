package com.MonitoreoViru.dto;

import jakarta.validation.constraints.*;

import java.util.List;

public record SectorConfigRequestDTO(
        @NotNull @DecimalMin(value = "0", inclusive = false) @DecimalMax("1")
        Double eficienciaRiego,
        @NotNull @Min(1) @Max(24) Integer horasRiegoDiarias,
        @NotNull @Positive Double areaTotalHa,
        @NotNull @Size(min = 12, max = 12) List<@NotNull @PositiveOrZero Double> kcPonderadoMeses,
        @Size(min = 12, max = 12) List<@NotNull @PositiveOrZero Double> areasMensualesHa,
        @Positive Long estacionId,
        @Positive Long cabeceraId,
        @DecimalMin("-89") @DecimalMax("89") Double latitudMeteo,
        @DecimalMin("-500") @DecimalMax("9000") Double altitudMeteoM,
        Boolean soloSimulacion
) {}

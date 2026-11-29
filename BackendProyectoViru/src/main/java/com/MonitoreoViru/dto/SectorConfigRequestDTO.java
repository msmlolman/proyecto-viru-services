package com.MonitoreoViru.dto;

import java.util.List;

public record SectorConfigRequestDTO(
        Double eficienciaRiego,
        Integer horasRiegoDiarias,
        Double areaTotalHa,
        List<Double> kcPonderadoMeses // Array de 12 números
) {}

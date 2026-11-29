package com.MonitoreoViru.dto;

import java.time.LocalDate;

public record CaudalResponseDTO(
        LocalDate fecha,
        String sectorNombre,
        Double etoMm,
        Double kcPonderado,
        Double caudalLs,      // Litros por segundo
        Double volumenM3      // Metros cúbicos totales del día
) {}
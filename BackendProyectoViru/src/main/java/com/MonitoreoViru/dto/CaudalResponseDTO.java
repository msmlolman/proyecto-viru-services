package com.MonitoreoViru.dto;

import com.MonitoreoViru.models.CaudalDiario;

import java.time.LocalDate;

public record CaudalResponseDTO(
        LocalDate fecha, String sectorNombre, double etoMm, double kcPonderado,
        double caudalLs, double volumenM3, double precipitacionMm, double areaHa,
        boolean simulada, Long cabeceraId
) {
    public static CaudalResponseDTO de(CaudalDiario resultado) {
        return new CaudalResponseDTO(resultado.getFecha(), resultado.getSector().getNombre(),
                resultado.getEtoMm(), resultado.getKcPonderado(), resultado.getCaudalLs(),
                resultado.getVolumenM3(), resultado.getPrecipitacionMm(), resultado.getAreaHa(),
                resultado.isSimulada(), resultado.getCabecera().getId());
    }
}

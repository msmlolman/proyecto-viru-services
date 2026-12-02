package com.MonitoreoViru.dto;

import com.MonitoreoViru.models.Dispositivo;
import com.MonitoreoViru.models.Sector;

import java.util.List;

public record SectorResponseDTO(
        Integer id, String nombre, Double eficienciaRiego, int horasRiegoDiarias,
        Double areaTotalHa, List<Double> kcPonderadoMeses, List<Double> areasMensualesHa,
        Long estacionId, Long cabeceraId, Double latitudMeteo, Double altitudMeteoM,
        boolean soloSimulacion, boolean configurado
) {
    public static SectorResponseDTO de(Sector sector) {
        return new SectorResponseDTO(sector.getId(), sector.getNombre(), sector.getEficienciaRiego(),
                sector.getHorasRiegoDiarias(), sector.getAreaTotalHa(), sector.getKcPonderadoMeses(),
                sector.getAreasMensualesHa(), id(sector.getEstacion()), id(sector.getCabecera()),
                sector.getLatitudMeteo(), sector.getAltitudMeteoM(), sector.isSoloSimulacion(), sector.configurado());
    }

    private static Long id(Dispositivo dispositivo) {
        return dispositivo == null ? null : dispositivo.getId();
    }
}

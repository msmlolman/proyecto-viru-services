package com.MonitoreoViru.controllers;

import com.MonitoreoViru.dto.CaudalResponseDTO;
import com.MonitoreoViru.exceptions.DatosMeteorologicosInsuficientesException;
import com.MonitoreoViru.services.SectorCalculationService;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/internal/eto")
public class InternalEToController {
    private final SectorCalculationService sectores;

    public InternalEToController(SectorCalculationService sectores) {
        this.sectores = sectores;
    }

    @PostMapping("/trigger")
    public CaudalResponseDTO trigger(
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate fecha,
            @RequestParam(required = false) Integer sectorId,
            @RequestParam(defaultValue = "false") boolean simulada) {
        if (sectorId != null) return sectores.calcular(sectorId, fecha, simulada);
        var configurados = sectores.listar().stream().filter(s -> s.configurado() && (simulada || !s.soloSimulacion()))
                .toList();
        if (configurados.size() != 1) {
            throw new DatosMeteorologicosInsuficientesException("Indica sectorId o configura un sector elegible.");
        }
        return sectores.calcular(configurados.get(0).id(), fecha, simulada);
    }
}

package com.MonitoreoViru.controllers;

import com.MonitoreoViru.dto.CaudalResponseDTO;
import com.MonitoreoViru.dto.CreateSectorRequestDTO;
import com.MonitoreoViru.dto.SectorConfigRequestDTO;
import com.MonitoreoViru.dto.SectorResponseDTO;
import com.MonitoreoViru.services.EToService;
import com.MonitoreoViru.services.SectorCalculationService;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;
import java.util.List;

@RestController
@RequestMapping("/api/admin/sectores")
public class SectorController {
    private final SectorCalculationService sectores;

    public SectorController(SectorCalculationService sectores) {
        this.sectores = sectores;
    }

    @GetMapping
    public List<SectorResponseDTO> listar() {
        return sectores.listar();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public String crear(@Valid @RequestBody CreateSectorRequestDTO request) {
        return "Sector creado con ID: " + sectores.crear(request.nombre());
    }

    @PostMapping("/{id}/configuracion")
    public String configurar(@PathVariable Integer id, @Valid @RequestBody SectorConfigRequestDTO config) {
        sectores.guardarConfiguracion(id, config);
        return "Configuración guardada exitosamente";
    }

    @GetMapping("/{id}/caudal")
    public CaudalResponseDTO obtener(@PathVariable Integer id,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate fecha,
            @RequestParam(defaultValue = "false") boolean simulada) {
        LocalDate consulta = fecha == null ? LocalDate.now(EToService.LIMA).minusDays(1) : fecha;
        return sectores.obtenerCaudal(id, consulta, simulada);
    }

    @PostMapping("/{id}/calcular-manual")
    public CaudalResponseDTO calcular(@PathVariable Integer id,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate fecha,
            @RequestParam(defaultValue = "false") boolean simulada) {
        return sectores.calcular(id, fecha, simulada);
    }

    @GetMapping("/caudales-recientes")
    public List<CaudalResponseDTO> recientes() {
        return sectores.recientes();
    }
}

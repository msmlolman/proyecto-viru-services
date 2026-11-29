package com.MonitoreoViru.controllers;

import com.MonitoreoViru.dto.CaudalResponseDTO;
import com.MonitoreoViru.dto.CreateSectorRequestDTO;
import com.MonitoreoViru.dto.SectorConfigRequestDTO;
import com.MonitoreoViru.models.Sector;
import com.MonitoreoViru.repository.SectorRepository;
import com.MonitoreoViru.services.EToService;
import com.MonitoreoViru.services.SectorCalculationService;
import jakarta.validation.Valid;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/admin/sectores")
public class SectorController {

    private final SectorCalculationService calculationService;
    private final SectorRepository sectorRepository;
    private final EToService etoService;

    public SectorController(SectorCalculationService calculationService,
                            SectorRepository sectorRepository,
                            EToService etoService) {
        this.calculationService = calculationService;
        this.sectorRepository = sectorRepository;
        this.etoService = etoService;
    }

    // 1. Crear un nuevo Sector
    @PostMapping
    public ResponseEntity<?> crearSector(@Valid @RequestBody CreateSectorRequestDTO request) {
        if (sectorRepository.findByNombre(request.nombre()).isPresent()) {
            return ResponseEntity.badRequest().body("El sector ya existe.");
        }

        Sector nuevoSector = new Sector(request.nombre());
        Sector guardado = sectorRepository.save(nuevoSector);

        return ResponseEntity.status(HttpStatus.CREATED).body("Sector creado con ID: " + guardado.getId());
    }

    // 2. Guardar la configuración del Excel (Kc, áreas, eficiencia)
    @PostMapping("/{id}/configuracion")
    public ResponseEntity<String> configurarSector(@PathVariable Integer id,
                                                   @RequestBody SectorConfigRequestDTO request) {
        try {
            calculationService.guardarConfiguracion(id, request);
            return ResponseEntity.ok("Configuración guardada exitosamente");
        } catch (Exception e) {
            return ResponseEntity.badRequest().body("Error: " + e.getMessage());
        }
    }

    // 3. Consultar el caudal calculado de un día específico
    @GetMapping("/{id}/caudal")
    public ResponseEntity<CaudalResponseDTO> obtenerCaudal(
            @PathVariable Integer id,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate fecha) {

        Sector sector = sectorRepository.findById(id)
                .orElseThrow(() -> new RuntimeException("Sector no encontrado"));

        LocalDate fechaConsulta = (fecha != null) ? fecha : LocalDate.now();

        try {
            CaudalResponseDTO response = calculationService.obtenerCaudal(sector, fechaConsulta);
            return ResponseEntity.ok(response);
        } catch (Exception e) {
            return ResponseEntity.notFound().build();
        }
    }

    // 4. Forzar el cálculo (Útil para validar la configuración o días sin Job automático)
    /***@PostMapping("/{id}/calcular-manual")
    public ResponseEntity<String> forzarCalculo(
            @PathVariable Integer id,
            @RequestParam @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate fecha) {
        try {
            Sector sector = sectorRepository.findById(id)
                    .orElseThrow(() -> new RuntimeException("Sector no encontrado"));

            // Obtenemos ETo y Lluvia reales de ese día desde la base de datos
            Double eto = etoService.obtenerEtoDeFecha(fecha);
            Double lluvia = etoService.obtenerPrecipitacionDeFecha(fecha);

            calculationService.calcularCaudalDiario(sector, eto, lluvia, fecha);
            return ResponseEntity.ok("Cálculo ejecutado para el sector " + sector.getNombre() + " en fecha " + fecha);
        } catch (Exception e) {
            return ResponseEntity.badRequest().body("Error al calcular: " + e.getMessage());
        }
    }***/
}
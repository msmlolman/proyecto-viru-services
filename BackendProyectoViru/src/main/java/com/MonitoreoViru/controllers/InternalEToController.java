package com.MonitoreoViru.controllers;

import com.MonitoreoViru.services.EToService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;

@RestController
@RequestMapping("/api/internal/eto")
public class InternalEToController {

    private final EToService etoService;

    public InternalEToController(EToService etoService) {
        this.etoService = etoService;
    }

    @PostMapping("/trigger")
    public ResponseEntity<String> triggerCalculation(@RequestParam String fecha) {
        LocalDate date = LocalDate.parse(fecha);
        // true means it calculates as EXACT (using the whole day's data)
        etoService.calculateDailyETo(date, true);
        return ResponseEntity.ok("Calculation triggered successfully for " + fecha);
    }
}

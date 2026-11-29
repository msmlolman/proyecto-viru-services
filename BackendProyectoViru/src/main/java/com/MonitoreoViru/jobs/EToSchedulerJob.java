package com.MonitoreoViru.jobs;

import com.MonitoreoViru.models.Sector;
import com.MonitoreoViru.repository.SectorRepository;
import com.MonitoreoViru.services.EToService;
import com.MonitoreoViru.services.SectorCalculationService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.time.ZoneId;
import java.util.List;

@Component
public class EToSchedulerJob {

    private static final Logger log = LoggerFactory.getLogger(EToSchedulerJob.class);

    private final EToService etoService;
    private final SectorRepository sectorRepository;
    private final SectorCalculationService sectorCalculationService;

    // Inyectamos todas las dependencias necesarias
    public EToSchedulerJob(EToService etoService,
                           SectorRepository sectorRepository,
                           SectorCalculationService sectorCalculationService) {
        this.etoService = etoService;
        this.sectorRepository = sectorRepository;
        this.sectorCalculationService = sectorCalculationService;
    }

    // Cálculo EXACTO a las 23:59
    @Scheduled(cron = "0 59 23 * * *", zone = "America/Bogota")
    public void ejecutarEToExacto() {
        log.info("Starting EXACT ETo calculation for today");

        LocalDate hoy = LocalDate.now(ZoneId.of("America/Bogota"));

        etoService.calculateDailyETo(hoy, true);

        Double etoHoy = etoService.obtenerEtoDeFecha(hoy);
        Double precipitacionHoy = etoService.obtenerPrecipitacionDeFecha(hoy); // <--- Cambiado

        List<Sector> sectores = sectorRepository.findAll();
        for (Sector sector : sectores) {
            try {
                // Solo calculamos si el sector tiene configuración (Kc y eficiencia)
                if (sector.getKcPonderadoMeses() != null && sector.getEficienciaRiego() != null) {
                    sectorCalculationService.calcularCaudalDiario(sector, etoHoy, precipitacionHoy, hoy);
                }
            } catch (Exception e) {
                log.error("Error calculando caudal para el sector: " + sector.getNombre(), e);
            }
        }
    }

    // Cálculo PROYECTADO a las 06:00
    @Scheduled(cron = "0 0 6 * * *", zone = "America/Bogota")
    public void ejecutarEToProyectado() {
        log.info("Starting PROJECTED ETo calculation for today");
        LocalDate hoy = LocalDate.now(ZoneId.of("America/Bogota"));
        etoService.calculateDailyETo(hoy, false);
    }
}
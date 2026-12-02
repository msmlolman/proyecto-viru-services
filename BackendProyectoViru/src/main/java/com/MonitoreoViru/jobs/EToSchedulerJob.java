package com.MonitoreoViru.jobs;

import com.MonitoreoViru.exceptions.DatosMeteorologicosInsuficientesException;
import com.MonitoreoViru.services.EToService;
import com.MonitoreoViru.services.SectorCalculationService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDate;

@Component
public class EToSchedulerJob {
    private static final Logger log = LoggerFactory.getLogger(EToSchedulerJob.class);
    private final SectorCalculationService sectores;

    public EToSchedulerJob(SectorCalculationService sectores) {
        this.sectores = sectores;
    }

    @Scheduled(cron = "0 5 0 * * *", zone = "America/Lima")
    public void calcularDiaCerrado() {
        LocalDate ayer = LocalDate.now(EToService.LIMA).minusDays(1);
        for (var sector : sectores.listar()) {
            if (!sector.configurado() || sector.soloSimulacion()) continue;
            try {
                sectores.calcular(sector.id(), ayer, false);
            } catch (DatosMeteorologicosInsuficientesException e) {
                log.info("Sector {} pendiente para {}. {}", sector.id(), ayer, e.getMessage());
            } catch (RuntimeException e) {
                log.error("Error calculando sector {} para {}", sector.id(), ayer, e);
            }
        }
    }
}

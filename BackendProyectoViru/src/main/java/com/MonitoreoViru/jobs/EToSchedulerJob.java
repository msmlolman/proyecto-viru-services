package com.MonitoreoViru.jobs;

import com.MonitoreoViru.services.EToService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.time.ZoneId;

@Component
public class EToSchedulerJob {

    private static final Logger log = LoggerFactory.getLogger(EToSchedulerJob.class);
    private final EToService etoService;

    public EToSchedulerJob(EToService etoService) {
        this.etoService = etoService;
    }

    // Exact calculation at 23:59 local time
    @Scheduled(cron = "0 59 23 * * *", zone = "America/Bogota")
    public void ejecutarEToExacto() {
        log.info("Starting EXACT ETo calculation for today");
        etoService.calculateDailyETo(LocalDate.now(ZoneId.of("America/Bogota")), true);
    }

    // Projected calculation at 06:00 local time
    @Scheduled(cron = "0 0 6 * * *", zone = "America/Bogota")
    public void ejecutarEToProyectado() {
        log.info("Starting PROJECTED ETo calculation for today");
        etoService.calculateDailyETo(LocalDate.now(ZoneId.of("America/Bogota")), false);
    }
}

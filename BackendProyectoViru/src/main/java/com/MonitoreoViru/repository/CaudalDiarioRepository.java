package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.CaudalDiario;
import com.MonitoreoViru.models.Dispositivo;
import com.MonitoreoViru.models.Sector;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.Optional;

public interface CaudalDiarioRepository extends JpaRepository<CaudalDiario, Long> {
    Optional<CaudalDiario> findBySectorAndFechaAndSimulada(Sector sector, LocalDate fecha, boolean simulada);

    Optional<CaudalDiario> findFirstBySectorAndCabeceraAndSimuladaOrderByFechaDesc(
            Sector sector, Dispositivo cabecera, boolean simulada);
}

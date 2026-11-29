package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.CaudalDiario;
import com.MonitoreoViru.models.Sector;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.time.LocalDate;
import java.util.Optional;

@Repository
public interface CaudalDiarioRepository extends JpaRepository<CaudalDiario, Long> {
    // Para buscar el resultado de un sector en una fecha específica
    Optional<CaudalDiario> findBySectorAndFecha(Sector sector, LocalDate fecha);
}

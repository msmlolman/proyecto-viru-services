package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.EToDiario;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.Optional;

public interface EToDiarioRepository extends JpaRepository<EToDiario, Long> {
    Optional<EToDiario> findByFechaAndTipo(LocalDate fecha, String tipo);
}

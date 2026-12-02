package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.Sector;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;

import java.util.List;
import java.util.Optional;

public interface SectorRepository extends JpaRepository<Sector, Integer> {
    Optional<Sector> findByNombre(String nombre);

    List<Sector> findAllByOrderByNombreAsc();

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select s from Sector s where s.id = :id")
    Optional<Sector> bloquear(Integer id);
}

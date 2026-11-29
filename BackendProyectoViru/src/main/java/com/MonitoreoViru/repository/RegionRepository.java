package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.Sector;
import org.springframework.data.jpa.repository.JpaRepository;

public interface RegionRepository extends JpaRepository<Sector, Integer> {
}

package com.MonitoreoViru.repository;

import com.MonitoreoViru.models.Lectura;
import com.MonitoreoViru.models.TipoDispositivo;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.Instant;
import java.util.List;

public interface LecturaRepository extends JpaRepository<Lectura, Long> {

    /** Used to ignore a webhook that is delivered twice. */
    boolean existsByDispositivoIdAndMedidoEn(Long dispositivoId, Instant medidoEn);

    /** All variables of the most recent measurement of every active device (one query). */
    @Query("""
            select l from Lectura l join fetch l.dispositivo d
            where d.activo = true
              and l.medidoEn = (select max(l2.medidoEn) from Lectura l2
                                where l2.dispositivo = l.dispositivo)
            """)
    List<Lectura> ultimasPorDispositivo();

    @Query("""
            select l from Lectura l join fetch l.dispositivo d
            where d.tipo = :tipo
              and l.medidoEn >= :start
              and l.medidoEn < :end
            """)
    List<Lectura> findByTipoAndMedidoEnBetween(
            @Param("tipo") TipoDispositivo tipo,
            @Param("start") Instant start,
            @Param("end") Instant end
    );

}

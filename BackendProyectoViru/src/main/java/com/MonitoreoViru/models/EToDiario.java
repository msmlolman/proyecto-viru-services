package com.MonitoreoViru.models;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.time.LocalDate;
import java.util.Map;

@Entity
@Table(name = "eto_diario")
@Getter
@NoArgsConstructor
public class EToDiario {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "sector_id", nullable = false)
    private Sector sector;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "estacion_id", nullable = false)
    private Dispositivo estacion;

    @Column(nullable = false)
    private LocalDate fecha;

    @Column(nullable = false)
    private boolean simulada;

    @Column(name = "eto_mm", nullable = false)
    private double etoMm;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "parametros_json", nullable = false, columnDefinition = "jsonb")
    private Map<String, Object> parametrosJson;

    @Column(name = "creado_en", nullable = false)
    private Instant creadoEn = Instant.now();

    public EToDiario(Sector sector, LocalDate fecha, boolean simulada, double etoMm,
                     Map<String, Object> parametrosJson) {
        this.sector = sector;
        this.estacion = sector.getEstacion();
        this.fecha = fecha;
        this.simulada = simulada;
        this.etoMm = etoMm;
        this.parametrosJson = parametrosJson;
    }
}

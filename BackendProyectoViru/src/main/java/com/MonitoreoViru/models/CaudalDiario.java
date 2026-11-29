package com.MonitoreoViru.models;

import com.MonitoreoViru.calculation.DemandaHidrica;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;

import java.time.Instant;
import java.time.LocalDate;

@Entity
@Table(name = "caudal_diario")
@Getter
@NoArgsConstructor
public class CaudalDiario {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "sector_id", nullable = false)
    private Sector sector;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "cabecera_id", nullable = false)
    private Dispositivo cabecera;

    @Column(nullable = false)
    private LocalDate fecha;

    @Column(nullable = false)
    private boolean simulada;

    @Column(name = "eto_mm", nullable = false)
    private double etoMm;

    @Column(name = "precipitacion_mm", nullable = false)
    private double precipitacionMm;

    @Column(name = "area_ha", nullable = false)
    private double areaHa;

    @Column(name = "kc_ponderado", nullable = false)
    private double kcPonderado;

    @Column(name = "caudal_ls", nullable = false)
    private double caudalLs;

    @Column(name = "volumen_m3", nullable = false)
    private double volumenM3;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt = Instant.now();

    public CaudalDiario(Sector sector, LocalDate fecha, boolean simulada, double etoMm, double precipitacionMm,
                        double kc, double areaHa, DemandaHidrica.Resultado demanda) {
        this.sector = sector;
        this.cabecera = sector.getCabecera();
        this.fecha = fecha;
        this.simulada = simulada;
        this.etoMm = etoMm;
        this.precipitacionMm = precipitacionMm;
        this.kcPonderado = kc;
        this.areaHa = areaHa;
        this.caudalLs = demanda.caudalLs();
        this.volumenM3 = demanda.volumenM3();
    }
}

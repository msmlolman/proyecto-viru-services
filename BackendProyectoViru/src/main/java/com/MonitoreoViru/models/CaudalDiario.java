package com.MonitoreoViru.models;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import java.time.Instant;
import java.time.LocalDate;

@Entity
@Table(name = "caudal_diario")
@Getter
@NoArgsConstructor // Required by JPA to fetch from DB
public class CaudalDiario {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "sector_id", nullable = false)
    private Sector sector;

    @Column(nullable = false)
    private LocalDate fecha;

    @Column(name = "eto_mm", nullable = false)
    private Double etoMm;

    @Column(name = "kc_ponderado", nullable = false)
    private Double kcPonderado;

    @Column(name = "caudal_ls", nullable = false)
    private Double caudalLs;

    @Column(name = "volumen_m3", nullable = false)
    private Double volumenM3;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    // --- STATIC FACTORY METHOD ---
    // This is how you create a NEW record. No setters needed.
    public static CaudalDiario crearNuevo(Sector sector, LocalDate fecha, Double etoMm,
                                          Double kcPonderado, Double caudalLs, Double volumenM3) {
        CaudalDiario nuevo = new CaudalDiario();
        nuevo.sector = sector;
        nuevo.fecha = fecha;
        nuevo.etoMm = etoMm;
        nuevo.kcPonderado = kcPonderado;
        nuevo.caudalLs = caudalLs;
        nuevo.volumenM3 = volumenM3;
        nuevo.createdAt = Instant.now();
        return nuevo;
    }
}
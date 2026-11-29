package com.MonitoreoViru.models;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.Instant;
import java.time.LocalDate;

@Entity
@Table(name = "eto_diario")
@Getter
@NoArgsConstructor
public class EToDiario {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(nullable = false)
    private LocalDate fecha;

    @Column(nullable = false, length = 20)
    private String tipo; // "EXACT" or "PROJECTED"

    @Column(name = "eto_mm", nullable = false)
    private Double etoMm;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "parametros_json", nullable = false, columnDefinition = "jsonb")
    private String parametrosJson;

    @Column(name = "creado_en", nullable = false)
    private Instant creadoEn = Instant.now();

    public EToDiario(LocalDate fecha, String tipo, Double etoMm, String parametrosJson) {
        this.fecha = fecha;
        this.tipo = tipo;
        this.etoMm = etoMm;
        this.parametrosJson = parametrosJson;
    }

    public void setEtoMm(Double etoMm) {
        this.etoMm = etoMm;
    }
    public void setParametrosJson(String parametrosJson) {
        this.parametrosJson = parametrosJson;
    }

}
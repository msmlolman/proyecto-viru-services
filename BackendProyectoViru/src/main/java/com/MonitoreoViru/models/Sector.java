package com.MonitoreoViru.models;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "sector")
@Getter
@NoArgsConstructor
public class Sector {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY) // Para que PostgreSQL asigne el ID automáticamente
    private Integer id;

    @Setter // Permitimos cambiar el nombre si hay un error de tipeo
    @Column(nullable = false, unique = true)
    private String nombre;

    @Column(name = "eficiencia_riego")
    private Double eficienciaRiego;

    @Column(name = "horas_riego_diarias")
    private Integer horasRiegoDiarias = 24;

    @Column(name = "area_total_ha")
    private Double areaTotalHa;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "kc_ponderado_meses", columnDefinition = "jsonb")
    private String kcPonderadoMeses;

    // Constructor para crear un sector limpio
    public Sector(String nombre) {
        this.nombre = nombre;
    }

    // Setters para la configuración (usados por el SectorCalculationService)
    public void setEficienciaRiego(Double eficienciaRiego) { this.eficienciaRiego = eficienciaRiego; }
    public void setHorasRiegoDiarias(Integer horasRiegoDiarias) { this.horasRiegoDiarias = horasRiegoDiarias; }
    public void setAreaTotalHa(Double areaTotalHa) { this.areaTotalHa = areaTotalHa; }
    public void setKcPonderadoMeses(String kcPonderadoMeses) { this.kcPonderadoMeses = kcPonderadoMeses; }
}
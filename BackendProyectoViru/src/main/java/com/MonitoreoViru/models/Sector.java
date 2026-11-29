package com.MonitoreoViru.models;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.util.List;

@Entity
@Table(name = "sector")
@Getter
@Setter
@NoArgsConstructor
public class Sector {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Integer id;

    @Column(nullable = false, unique = true, length = 120)
    private String nombre;

    @Column(name = "eficiencia_riego")
    private Double eficienciaRiego;

    @Column(name = "horas_riego_diarias", nullable = false)
    private int horasRiegoDiarias = 24;

    @Column(name = "area_total_ha")
    private Double areaTotalHa;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "kc_ponderado_meses", columnDefinition = "jsonb")
    private List<Double> kcPonderadoMeses;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "areas_mensuales_ha", columnDefinition = "jsonb")
    private List<Double> areasMensualesHa;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "estacion_id")
    private Dispositivo estacion;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "cabecera_id", unique = true)
    private Dispositivo cabecera;

    @Column(name = "latitud_meteo")
    private Double latitudMeteo;

    @Column(name = "altitud_meteo_m")
    private Double altitudMeteoM;

    @Column(name = "solo_simulacion", nullable = false)
    private boolean soloSimulacion;

    public Sector(String nombre) {
        this.nombre = nombre;
    }

    public boolean configurado() {
        return eficienciaRiego != null && areaTotalHa != null && kcPonderadoMeses != null
                && estacion != null && cabecera != null && latitudMeteo != null && altitudMeteoM != null;
    }

    public double areaEn(int mes) {
        return areasMensualesHa == null ? areaTotalHa : areasMensualesHa.get(mes - 1);
    }
}

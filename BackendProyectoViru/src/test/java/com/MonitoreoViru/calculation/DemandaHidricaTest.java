package com.MonitoreoViru.calculation;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class DemandaHidricaTest {
    @Test
    void reproduceNoviembreDelExcelConAreaActivaYConversionCorrecta() {
        var demanda = DemandaHidrica.estimar(
                108.6, 0.31304347826086953, 0.760028735632184, 348, 0.4275, 24, 30);

        assertEquals(258.2365431157067, demanda.caudalLs(), 1e-8);
        assertEquals(669349.1197559117, demanda.volumenM3(), 1e-6);
    }

    @Test
    void unaLaminaDeUnMilimetroSobreUnaHectareaEquivaleADiezMetrosCubicos() {
        var demanda = DemandaHidrica.estimar(1, 0, 1, 1, 1, 24, 1);

        assertEquals(10, demanda.volumenM3(), 1e-9);
        assertEquals(10 / 86.4, demanda.caudalLs(), 1e-9);
    }

    @Test
    void laLluviaPuedeCubrirTodaLaDemanda() {
        var demanda = DemandaHidrica.estimar(3.5, 4, 1, 348, 0.4275, 24, 1);

        assertEquals(0, demanda.caudalLs(), 1e-9);
        assertEquals(0, demanda.volumenM3(), 1e-9);
    }
}

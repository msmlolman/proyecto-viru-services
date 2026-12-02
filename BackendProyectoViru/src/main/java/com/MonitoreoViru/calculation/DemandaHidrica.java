package com.MonitoreoViru.calculation;

public final class DemandaHidrica {
    private DemandaHidrica() {}

    public record Resultado(double caudalLs, double volumenM3) {}

    /** Las láminas corresponden al período de dias indicado, en milímetros. */
    public static Resultado estimar(double etoMm, double lluviaMm, double kc, double areaHa,
                                    double eficiencia, int horasDiarias, int dias) {
        double deficitMm = Math.max(0, etoMm * kc - lluviaMm);
        double volumenM3 = deficitMm * 10 * areaHa / eficiencia;
        return new Resultado(volumenM3 / (3.6 * horasDiarias * dias), volumenM3);
    }
}

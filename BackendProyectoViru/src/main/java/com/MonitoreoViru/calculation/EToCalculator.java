package com.MonitoreoViru.calculation;

import com.MonitoreoViru.dto.DailyWeatherSummaryDTO;
import org.springframework.stereotype.Component;

@Component
public class EToCalculator {

    // FAO-56 Penman-Monteith
    public double calculateETo(DailyWeatherSummaryDTO data, double latitude, double altitude, int dayOfYear) {
        double tmean = data.tmean().doubleValue();
        double tmax = data.tmax().doubleValue();
        double tmin = data.tmin().doubleValue();
        double rh = data.rhMean().doubleValue();
        double u2 = data.windSpeed2m().doubleValue();
        double rs = data.radiationMJ().doubleValue();

        // 1. Presión atmosférica según la altitud de la estación
        double p = 101.3 * Math.pow((293 - 0.0065 * altitude) / 293, 5.26);
        double gamma = 0.000665 * p;

        // 2. Delta (Slope of vapor pressure curve)
        double delta = 4098 * (0.6108 * Math.exp((17.27 * tmean) / (tmean + 237.3))) / Math.pow(tmean + 237.3, 2);

        // 3. Vapor Pressures
        double es = (saturationVaporPressure(tmax) + saturationVaporPressure(tmin)) / 2.0;
        double ea = (rh / 100.0) * es;
        double vpd = es - ea;

        // 4. Extraterrestrial Radiation (Ra)
        double ra = calculateRa(latitude, dayOfYear);

        // 5. Net Radiation (Rn)
        double rso = (0.75 + 2e-5 * altitude) * ra;
        double claridad = rso > 0 ? Math.max(0.3, Math.min(1.0, rs / rso)) : 0.3;
        double rns = (1 - 0.23) * rs;
        double rnl = (4.903e-9) * (Math.pow(tmax + 273.16, 4) + Math.pow(tmin + 273.16, 4)) / 2.0 * (0.34 - 0.14 * Math.sqrt(ea)) * (1.35 * claridad - 0.35);
        double rn = rns - rnl;

        // 6. ETo Calculation (G = 0 for daily)
        double numerator = (0.408 * delta * rn) + (gamma * (900.0 / (tmean + 273.0)) * u2 * vpd);
        double denominator = delta + gamma * (1 + 0.34 * u2);

        return Math.max(0, numerator / denominator);
    }

    private double saturationVaporPressure(double tempC) {
        return 0.6108 * Math.exp((17.27 * tempC) / (tempC + 237.3));
    }

    private double calculateRa(double latitude, int dayOfYear) {
        double latRad = Math.toRadians(latitude);
        double dr = 1 + 0.033 * Math.cos((2 * Math.PI / 365) * dayOfYear);
        double delta = 0.409 * Math.sin((2 * Math.PI / 365) * dayOfYear - 1.39);
        double cosOmega = -Math.tan(latRad) * Math.tan(delta);
        double omega = Math.acos(Math.max(-1, Math.min(1, cosOmega)));
        return (24 * 60 / Math.PI) * 0.0820 * dr * (omega * Math.sin(latRad) * Math.sin(delta) + Math.cos(latRad) * Math.cos(delta) * Math.sin(omega));
    }
}

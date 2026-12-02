package com.MonitoreoViru.services;

import com.MonitoreoViru.calculation.DemandaHidrica;
import com.MonitoreoViru.dto.CaudalResponseDTO;
import com.MonitoreoViru.dto.SectorConfigRequestDTO;
import com.MonitoreoViru.dto.SectorResponseDTO;
import com.MonitoreoViru.exceptions.DatosMeteorologicosInsuficientesException;
import com.MonitoreoViru.exceptions.RecursoNoEncontradoException;
import com.MonitoreoViru.models.*;
import com.MonitoreoViru.repository.CaudalDiarioRepository;
import com.MonitoreoViru.repository.DispositivoRepository;
import com.MonitoreoViru.repository.EToDiarioRepository;
import com.MonitoreoViru.repository.SectorRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;

@Service
public class SectorCalculationService {
    private final SectorRepository sectores;
    private final DispositivoRepository dispositivos;
    private final CaudalDiarioRepository caudales;
    private final EToDiarioRepository calculosEto;
    private final EToService clima;

    public SectorCalculationService(SectorRepository sectores, DispositivoRepository dispositivos,
                                    CaudalDiarioRepository caudales, EToDiarioRepository calculosEto,
                                    EToService clima) {
        this.sectores = sectores;
        this.dispositivos = dispositivos;
        this.caudales = caudales;
        this.calculosEto = calculosEto;
        this.clima = clima;
    }

    @Transactional(readOnly = true)
    public List<SectorResponseDTO> listar() {
        return sectores.findAllByOrderByNombreAsc().stream().map(SectorResponseDTO::de).toList();
    }

    @Transactional
    public Integer crear(String nombre) {
        String normalizado = nombre.strip();
        if (sectores.findByNombre(normalizado).isPresent()) {
            throw new IllegalArgumentException("El sector ya existe.");
        }
        return sectores.save(new Sector(normalizado)).getId();
    }

    @Transactional
    public void guardarConfiguracion(Integer id, SectorConfigRequestDTO config) {
        Sector sector = bloquear(id);
        if (!Double.isFinite(config.areaTotalHa())
                || config.kcPonderadoMeses().stream().anyMatch(kc -> !Double.isFinite(kc))
                || (config.areasMensualesHa() != null && config.areasMensualesHa().stream()
                .anyMatch(area -> !Double.isFinite(area) || area > config.areaTotalHa()))) {
            throw new IllegalArgumentException("Verifica el área total, las áreas mensuales y los Kc.");
        }
        sector.setEficienciaRiego(config.eficienciaRiego());
        sector.setHorasRiegoDiarias(config.horasRiegoDiarias());
        sector.setAreaTotalHa(config.areaTotalHa());
        sector.setKcPonderadoMeses(List.copyOf(config.kcPonderadoMeses()));
        sector.setAreasMensualesHa(config.areasMensualesHa() == null ? null : List.copyOf(config.areasMensualesHa()));
        if (config.estacionId() != null) {
            sector.setEstacion(dispositivo(config.estacionId(), TipoDispositivo.ESTACION_METEO));
        }
        if (config.cabeceraId() != null) {
            sector.setCabecera(dispositivo(config.cabeceraId(), TipoDispositivo.CAUDALIMETRO_CANAL));
        }
        if (config.latitudMeteo() != null) sector.setLatitudMeteo(config.latitudMeteo());
        if (config.altitudMeteoM() != null) sector.setAltitudMeteoM(config.altitudMeteoM());
        if (config.soloSimulacion() != null) sector.setSoloSimulacion(config.soloSimulacion());
    }

    @Transactional
    public CaudalResponseDTO calcular(Integer id, LocalDate fecha, boolean simulada) {
        if (!fecha.isBefore(LocalDate.now(EToService.LIMA))) {
            throw new DatosMeteorologicosInsuficientesException("Selecciona un día completo anterior al actual.");
        }
        Sector sector = bloquear(id);
        if (!sector.configurado() || (sector.isSoloSimulacion() && !simulada)
                || !sector.getEstacion().isActivo() || !sector.getCabecera().isActivo()) {
            throw new DatosMeteorologicosInsuficientesException(
                    "Configura los parámetros, la estación y la cabecera activas para el tipo de lectura elegido.");
        }
        Optional<CaudalDiario> existente = caudales.findBySectorAndFechaAndSimulada(sector, fecha, simulada);
        if (existente.isPresent()) return CaudalResponseDTO.de(existente.get());

        var meteo = clima.calcular(sector, fecha, simulada);
        int mes = fecha.getMonthValue();
        double area = sector.areaEn(mes);
        double kc = sector.getKcPonderadoMeses().get(mes - 1);
        var demanda = DemandaHidrica.estimar(meteo.etoMm(), meteo.precipitacionMm(), kc, area,
                sector.getEficienciaRiego(), sector.getHorasRiegoDiarias(), 1);
        calculosEto.save(new EToDiario(sector, fecha, simulada, meteo.etoMm(), meteo.parametros()));
        var caudal = caudales.save(new CaudalDiario(sector, fecha, simulada, meteo.etoMm(),
                meteo.precipitacionMm(), kc, area, demanda));
        return CaudalResponseDTO.de(caudal);
    }

    @Transactional(readOnly = true)
    public CaudalResponseDTO obtenerCaudal(Integer id, LocalDate fecha, boolean simulada) {
        Sector sector = sectores.findById(id).orElseThrow(SectorCalculationService::noEncontrado);
        return caudales.findBySectorAndFechaAndSimulada(sector, fecha, simulada)
                .map(CaudalResponseDTO::de)
                .orElseThrow(() -> new RecursoNoEncontradoException("Aún no hay cálculo para esa fecha y origen."));
    }

    @Transactional(readOnly = true)
    public List<CaudalResponseDTO> recientes() {
        var resultados = new ArrayList<CaudalResponseDTO>();
        for (Sector sector : sectores.findAllByOrderByNombreAsc()) {
            if (sector.getCabecera() == null || !sector.getCabecera().isActivo()) continue;
            if (!sector.isSoloSimulacion()) agregarReciente(resultados, sector, false);
            agregarReciente(resultados, sector, true);
        }
        return resultados;
    }

    private void agregarReciente(List<CaudalResponseDTO> resultados, Sector sector, boolean simulada) {
        caudales.findFirstBySectorAndCabeceraAndSimuladaOrderByFechaDesc(sector, sector.getCabecera(), simulada)
                .map(CaudalResponseDTO::de).ifPresent(resultados::add);
    }

    private Dispositivo dispositivo(Long id, TipoDispositivo tipo) {
        return dispositivos.findById(id).filter(d -> d.isActivo() && d.getTipo() == tipo)
                .orElseThrow(() -> new IllegalArgumentException("Selecciona un sensor activo del tipo " + tipo + "."));
    }

    private Sector bloquear(Integer id) {
        return sectores.bloquear(id).orElseThrow(SectorCalculationService::noEncontrado);
    }

    private static RecursoNoEncontradoException noEncontrado() {
        return new RecursoNoEncontradoException("Sector no encontrado.");
    }
}

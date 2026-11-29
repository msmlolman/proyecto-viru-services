package com.MonitoreoViru.services;

import com.MonitoreoViru.dto.CaudalResponseDTO;
import com.MonitoreoViru.dto.SectorConfigRequestDTO;
import com.MonitoreoViru.models.CaudalDiario;
import com.MonitoreoViru.models.Sector;
import com.MonitoreoViru.repository.CaudalDiarioRepository;
import com.MonitoreoViru.repository.SectorRepository;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.util.List;
import java.util.Optional;

@Service
public class SectorCalculationService {

    private static final Logger log = LoggerFactory.getLogger(SectorCalculationService.class);

    private final SectorRepository sectorRepository;
    private final CaudalDiarioRepository caudalRepository;
    private final ObjectMapper objectMapper;

    public SectorCalculationService(SectorRepository sectorRepository,
                                    CaudalDiarioRepository caudalRepository,
                                    ObjectMapper objectMapper) {
        this.sectorRepository = sectorRepository;
        this.caudalRepository = caudalRepository;
        this.objectMapper = objectMapper;
    }

    // 1. Guardar la configuración del Admin
    @Transactional
    public void guardarConfiguracion(Integer sectorId, SectorConfigRequestDTO config) throws Exception {
        Sector sector = sectorRepository.findById(sectorId)
                .orElseThrow(() -> new RuntimeException("Sector no encontrado"));

        sector.setEficienciaRiego(config.eficienciaRiego());
        sector.setHorasRiegoDiarias(config.horasRiegoDiarias());
        sector.setAreaTotalHa(config.areaTotalHa());

        // Convertimos la lista de Java al String JSONB para PostgreSQL
        String kcJson = objectMapper.writeValueAsString(config.kcPonderadoMeses());
        sector.setKcPonderadoMeses(kcJson);

        sectorRepository.save(sector);
        log.info("Configuración guardada para el sector: {}", sector.getNombre());
    }

    // 2. El cálculo diario (El "Excel" en Java)
    @Transactional
    public void calcularCaudalDiario(Sector sector, double etoMm, double precipitacionMm, LocalDate fecha) throws Exception {

        // Validar que el sector tenga configuración
        if (sector.getKcPonderadoMeses() == null || sector.getEficienciaRiego() == null) {
            log.warn("El sector {} no tiene configuración completa. Saltando cálculo.", sector.getNombre());
            return;
        }

        // A. Obtener el Kc del mes actual
        List<Double> kcList = objectMapper.readValue(
                sector.getKcPonderadoMeses(),
                new TypeReference<List<Double>>() {}
        );
        int mesIndex = fecha.getMonthValue() - 1; // 0 = Enero, 11 = Diciembre
        double kcActual = kcList.get(mesIndex);

        // B. Fórmulas del Excel
        // Evapotranspiracion Real (ETc)
        double etc = etoMm * kcActual;

        // Deficit (Demanda Unitaria Neta) -> Max(0, ETc - Lluvia)
        double deficitMm = Math.max(0, etc - precipitacionMm);

        // Demanda Unitaria (m3/ha) -> deficit * 10
        double demandaUnitariaM3Ha = deficitMm * 10;

        // Requerimiento Bruto (m3/ha) -> demanda / eficiencia
        double reqBrutoM3Ha = demandaUnitariaM3Ha / sector.getEficienciaRiego();

        // Caudal (l/s) -> (reqBruto * areaTotal) / (3.6 * horasRiego)
        double caudalLs = (reqBrutoM3Ha * sector.getAreaTotalHa()) / (3.6 * sector.getHorasRiegoDiarias());

        // Volumen Total (m3) -> caudal * horas * 3600 / 1000
        double volumenM3 = (caudalLs * sector.getHorasRiegoDiarias() * 3600) / 1000.0;

        // C. Verificar si ya existe el registro para esta fecha
        Optional<CaudalDiario> existente = caudalRepository.findBySectorAndFecha(sector, fecha);

        if (existente.isPresent()) {
            // Si ya existe, es un registro histórico inmutable. No lo modificamos.
            log.warn("El caudal para el sector {} en la fecha {} ya fue calculado. No se sobrescribe.",
                    sector.getNombre(), fecha);
            return;
        }

        // D. Crear y guardar el nuevo registro usando el Factory Method
        CaudalDiario nuevoCaudal = CaudalDiario.crearNuevo(
                sector,
                fecha,
                etoMm,
                kcActual,
                caudalLs,
                volumenM3
        );

        caudalRepository.save(nuevoCaudal);
        log.info("Caudal calculado para el sector {}: {} l/s", sector.getNombre(), caudalLs);
    }

    // 3. Obtener el resultado para el Admin
    public CaudalResponseDTO obtenerCaudal(Sector sector, LocalDate fecha) {
        CaudalDiario resultado = caudalRepository.findBySectorAndFecha(sector, fecha)
                .orElseThrow(() -> new RuntimeException("No hay cálculo de caudal para la fecha: " + fecha));

        return new CaudalResponseDTO(
                resultado.getFecha(),
                sector.getNombre(),
                resultado.getEtoMm(),
                resultado.getKcPonderado(),
                resultado.getCaudalLs(),
                resultado.getVolumenM3()
        );
    }
}
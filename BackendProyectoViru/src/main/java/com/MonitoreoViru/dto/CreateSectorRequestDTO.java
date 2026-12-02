package com.MonitoreoViru.dto;

import jakarta.validation.constraints.NotBlank;

public record CreateSectorRequestDTO(
        @NotBlank(message = "El nombre del sector es obligatorio")
        String nombre
) {}
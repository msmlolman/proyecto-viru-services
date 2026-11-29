package com.MonitoreoViru.mapper;

import com.MonitoreoViru.dto.UserResponseDTO;
import com.MonitoreoViru.models.Role;
import com.MonitoreoViru.models.User;
import javax.annotation.processing.Generated;
import org.springframework.stereotype.Component;

@Generated(
    value = "org.mapstruct.ap.MappingProcessor",
    date = "2026-11-29T00:15:43-0500",
    comments = "version: 1.6.3, compiler: javac, environment: Java 25.0.4.1 (Eclipse Adoptium)"
)
@Component
public class UserMapperImpl implements UserMapper {

    @Override
    public UserResponseDTO toResponseDTO(User user) {
        if ( user == null ) {
            return null;
        }

        Long id = null;
        String nombre = null;
        String correo = null;
        Role role = null;

        id = user.getId();
        nombre = user.getNombre();
        correo = user.getCorreo();
        role = user.getRole();

        UserResponseDTO userResponseDTO = new UserResponseDTO( id, nombre, correo, role );

        return userResponseDTO;
    }
}

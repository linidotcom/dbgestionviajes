-- ============================================================
--  FleetSync – Sistema de Gestión de Flotas y Entregas
--  Esquema relacional (6 tablas) con integridad referencial
--  Motor: MySQL 8.0 / MariaDB 10.11 (InnoDB, utf8mb4)
-- ============================================================

USE DBFLEETSYNC;

-- Aseguramos motor e idioma por defecto coherentes con coordenadas y acentos
SET NAMES utf8mb4;

-- ------------------------------------------------------------
-- 1) CONDUCTOR  (recurso humano de la flota)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS conductor (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    nombre        VARCHAR(100) NOT NULL,
    email         VARCHAR(120) UNIQUE NOT NULL,
    telefono      VARCHAR(30),
    num_licencia  VARCHAR(30) UNIQUE NOT NULL,
    estado        ENUM('disponible', 'en_ruta', 'inactivo') NOT NULL DEFAULT 'disponible',
    creado_en     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 2) VEHICULO  (recurso material; 0..1 conductor asignado)
--    Si se borra el conductor, el vehículo NO se borra: queda libre.
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vehiculo (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    placa         VARCHAR(15) UNIQUE NOT NULL,
    tipo          ENUM('moto', 'furgoneta', 'camion') NOT NULL,
    capacidad_kg  DECIMAL(8, 2) NOT NULL,
    estado        ENUM('activo', 'mantenimiento', 'inactivo') NOT NULL DEFAULT 'activo',
    conductor_id  INT NULL,
    FOREIGN KEY (conductor_id) REFERENCES conductor(id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 3) CENTRO_DISTRIBUCION  (almacén/hub origen de las entregas)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS centro_distribucion (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    nombre     VARCHAR(120) NOT NULL,
    ciudad     VARCHAR(80)  NOT NULL,
    direccion  VARCHAR(200),
    lat        DECIMAL(10, 7) NOT NULL,
    lon        DECIMAL(10, 7) NOT NULL
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 4) CLIENTE  (destinatario de la entrega, geolocalizado)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cliente (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    nombre     VARCHAR(100) NOT NULL,
    email      VARCHAR(120) UNIQUE NOT NULL,
    telefono   VARCHAR(30),
    direccion  VARCHAR(200),
    lat        DECIMAL(10, 7) NOT NULL,
    lon        DECIMAL(10, 7) NOT NULL
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 5) ENTREGA  (hecho central: relaciona cliente + vehículo + centro)
--    - Si se borra el cliente, sus entregas se borran (CASCADE).
--    - Si se borra el centro, se impide (RESTRICT) para no perder historial.
--    - Si se borra el vehículo, la entrega conserva el registro (SET NULL).
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS entrega (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    cliente_id        INT NOT NULL,
    centro_id         INT NOT NULL,
    vehiculo_id       INT NULL,
    fecha_programada  DATETIME NOT NULL,
    fecha_entrega     DATETIME NULL,
    peso_kg           DECIMAL(8, 2) NOT NULL,
    costo             DECIMAL(10, 2) NOT NULL,
    estado            ENUM('pendiente', 'en_transito', 'entregado', 'fallido')
                          NOT NULL DEFAULT 'pendiente',
    FOREIGN KEY (cliente_id)  REFERENCES cliente(id)             ON DELETE CASCADE,
    FOREIGN KEY (centro_id)   REFERENCES centro_distribucion(id) ON DELETE RESTRICT,
    FOREIGN KEY (vehiculo_id) REFERENCES vehiculo(id)            ON DELETE SET NULL,
    INDEX idx_entrega_estado (estado),
    INDEX idx_entrega_fecha  (fecha_programada)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 6) EVENTO_ENTREGA  (rastreo/tracking; 1 entrega -> N eventos)
--    Tabla débil dependiente de entrega (CASCADE).
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS evento_entrega (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    entrega_id   INT NOT NULL,
    momento      DATETIME NOT NULL,
    tipo_evento  ENUM('creada', 'recogida', 'en_camino', 'entregada', 'incidencia') NOT NULL,
    lat          DECIMAL(10, 7),
    lon          DECIMAL(10, 7),
    nota         VARCHAR(255),
    FOREIGN KEY (entrega_id) REFERENCES entrega(id) ON DELETE CASCADE,
    INDEX idx_evento_entrega (entrega_id)
) ENGINE=InnoDB;

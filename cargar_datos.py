#!/usr/bin/env python3
"""
FleetSync - Carga masiva de datos sintéticos realistas en DBFLEETSYNC.

Genera de forma COHERENTE:
  - conductores, vehiculos (con conductor asignado)
  - centros de distribucion (hubs) en ciudades reales
  - clientes geolocalizados alrededor de cada hub (modelo de "ultima milla")
  - entregas que relacionan cliente + centro + vehiculo
  - eventos de rastreo (tracking) por entrega, en orden cronologico

Decision de diseno geografico:
  En logistica de ULTIMA MILLA las entregas se reparten dentro del radio de
  una ciudad, no entre ciudades lejanas. Por eso generamos coordenadas como
  (lat_base, lon_base) +/- un pequeno offset aleatorio. Esto es mas realista
  que geocodificar nombres de ciudad y evita miles de llamadas a Nominatim
  (que esta limitado a 1 req/seg). Si se desea geocodificacion online real,
  poner USAR_GEOPY = True (requiere `pip install geopy` y conexion).
"""

import random
from datetime import timedelta

import mysql.connector
from faker import Faker

# ----------------------------------------------------------------------
# CONFIGURACION
# ----------------------------------------------------------------------
NUM_CONDUCTORES = 40
NUM_VEHICULOS   = 35
NUM_CLIENTES    = 300
NUM_ENTREGAS    = 800          # <-- AJUSTA AQUI EL VOLUMEN DE DATOS
USAR_GEOPY      = False         # True = geocodificacion online (lento)

DB_CONFIG = {
    "host": "localhost",
    "user": "admin",
    "password": "adminpass",
    "database": "DBFLEETSYNC",
}

fake = Faker("es_ES")

# Centros de distribucion: (nombre, ciudad, lat_base, lon_base)
CENTROS = [
    ("Hub Norte Madrid",   "Madrid",            40.4637, -3.7492),
    ("Hub Barcelona Port", "Barcelona",         41.3851,  2.1734),
    ("Hub Valencia",       "Valencia",          39.4699, -0.3763),
    ("Hub CDMX Centro",    "Ciudad de Mexico",  19.4326, -99.1332),
    ("Hub Buenos Aires",   "Buenos Aires",     -34.6037, -58.3816),
    ("Hub Bogota",         "Bogota",             4.7110, -74.0721),
]

TIPOS_VEHICULO = {
    "moto":      (15, 40),     # (capacidad_kg min, max)
    "furgoneta": (400, 1200),
    "camion":    (2000, 8000),
}


def coord_alrededor(lat_base, lon_base, radio_km=12):
    """Devuelve una coordenada aleatoria dentro de ~radio_km del centro."""
    # 1 grado lat ~= 111 km. Escalamos el offset en grados.
    delta = radio_km / 111.0
    lat = lat_base + random.uniform(-delta, delta)
    lon = lon_base + random.uniform(-delta, delta)
    return round(lat, 7), round(lon, 7)


def geocodificar_centros():
    """Opcional: reemplaza lat/lon base con geocodificacion real via geopy."""
    if not USAR_GEOPY:
        return CENTROS
    from geopy.geocoders import Nominatim
    import time
    geo = Nominatim(user_agent="fleetsync_edu/1.0")
    out = []
    for nombre, ciudad, lat, lon in CENTROS:
        try:
            loc = geo.geocode(ciudad)
            if loc:
                lat, lon = loc.latitude, loc.longitude
            time.sleep(1.2)  # respetar limite de Nominatim
        except Exception as e:
            print(f"  Aviso: no se geocodifico {ciudad}: {e}")
        out.append((nombre, ciudad, lat, lon))
    return out


def main():
    centros = geocodificar_centros()
    conn = mysql.connector.connect(**DB_CONFIG)
    cur = conn.cursor()

    try:
        # 1) CONDUCTORES -------------------------------------------------
        conductor_ids = []
        for _ in range(NUM_CONDUCTORES):
            cur.execute(
                "INSERT INTO conductor (nombre, email, telefono, num_licencia, estado) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    fake.name(),
                    fake.unique.email(),
                    fake.phone_number(),
                    fake.unique.bothify(text="LIC-########"),
                    random.choice(["disponible", "en_ruta", "inactivo"]),
                ),
            )
            conductor_ids.append(cur.lastrowid)

        # 2) VEHICULOS ---------------------------------------------------
        vehiculo_ids = []
        for _ in range(NUM_VEHICULOS):
            tipo = random.choice(list(TIPOS_VEHICULO.keys()))
            cap_min, cap_max = TIPOS_VEHICULO[tipo]
            cur.execute(
                "INSERT INTO vehiculo (placa, tipo, capacidad_kg, estado, conductor_id) "
                "VALUES (%s, %s, %s, %s, %s)",
                (
                    fake.unique.license_plate(),
                    tipo,
                    round(random.uniform(cap_min, cap_max), 2),
                    random.choices(["activo", "mantenimiento", "inactivo"],
                                   weights=[80, 12, 8])[0],
                    random.choice(conductor_ids),
                ),
            )
            vehiculo_ids.append((cur.lastrowid, tipo, cap_max))

        # 3) CENTROS DE DISTRIBUCION ------------------------------------
        centro_data = []  # (id, lat, lon)
        for nombre, ciudad, lat, lon in centros:
            cur.execute(
                "INSERT INTO centro_distribucion (nombre, ciudad, direccion, lat, lon) "
                "VALUES (%s, %s, %s, %s, %s)",
                (nombre, ciudad, fake.street_address(), lat, lon),
            )
            centro_data.append((cur.lastrowid, lat, lon))

        # 4) CLIENTES (geolocalizados alrededor de un centro al azar) ----
        cliente_data = []  # (id, centro_asignado_idx, lat, lon)
        for _ in range(NUM_CLIENTES):
            c_idx = random.randrange(len(centro_data))
            _, clat, clon = centro_data[c_idx]
            lat, lon = coord_alrededor(clat, clon)
            cur.execute(
                "INSERT INTO cliente (nombre, email, telefono, direccion, lat, lon) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (fake.name(), fake.unique.email(), fake.phone_number(),
                 fake.street_address(), lat, lon),
            )
            cliente_data.append((cur.lastrowid, c_idx, lat, lon))

        # 5) ENTREGAS + 6) EVENTOS DE RASTREO ---------------------------
        for _ in range(NUM_ENTREGAS):
            cli_id, c_idx, dlat, dlon = random.choice(cliente_data)
            centro_id = centro_data[c_idx][0]          # entrega sale del hub del cliente
            veh_id, _tipo, veh_cap = random.choice(vehiculo_ids)

            peso = round(random.uniform(0.5, min(veh_cap, 50.0)), 2)
            costo = round(peso * random.uniform(0.8, 2.5) + random.uniform(2, 10), 2)
            estado = random.choices(
                ["pendiente", "en_transito", "entregado", "fallido"],
                weights=[15, 20, 60, 5],
            )[0]

            fecha_prog = fake.date_time_between(start_date="-3mo", end_date="now")
            fecha_entrega = None
            if estado == "entregado":
                fecha_entrega = fecha_prog + timedelta(hours=random.randint(2, 72))

            cur.execute(
                "INSERT INTO entrega "
                "(cliente_id, centro_id, vehiculo_id, fecha_programada, "
                " fecha_entrega, peso_kg, costo, estado) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (cli_id, centro_id, veh_id, fecha_prog, fecha_entrega,
                 peso, costo, estado),
            )
            entrega_id = cur.lastrowid

            # Eventos coherentes con el estado (orden cronologico)
            secuencia = ["creada"]
            if estado in ("en_transito", "entregado"):
                secuencia += ["recogida", "en_camino"]
            if estado == "entregado":
                secuencia += ["entregada"]
            if estado == "fallido":
                secuencia += ["recogida", "incidencia"]

            momento = fecha_prog
            for tipo_ev in secuencia:
                momento += timedelta(minutes=random.randint(20, 240))
                cur.execute(
                    "INSERT INTO evento_entrega "
                    "(entrega_id, momento, tipo_evento, lat, lon, nota) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (entrega_id, momento, tipo_ev,
                     round(dlat + random.uniform(-0.02, 0.02), 7),
                     round(dlon + random.uniform(-0.02, 0.02), 7),
                     fake.sentence(nb_words=6)),
                )

        conn.commit()
        print("Carga completada:")
        print(f"  conductores : {NUM_CONDUCTORES}")
        print(f"  vehiculos   : {NUM_VEHICULOS}")
        print(f"  centros     : {len(centros)}")
        print(f"  clientes    : {NUM_CLIENTES}")
        print(f"  entregas    : {NUM_ENTREGAS}")

    except Exception as e:
        conn.rollback()
        print(f"ERROR al insertar (se hizo rollback): {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
FleetSync - Respaldo logico automatico de DBFLEETSYNC.

Flujo:
  1. Ejecuta mysqldump DENTRO del contenedor Docker (docker exec).
  2. Valida que el .sql generado no este vacio ni corrupto.
  3. Aplica politica de retencion: borra respaldos mas viejos que RETENTION_DAYS.

Flags de mysqldump usados y por que:
  --single-transaction : toma una "foto" consistente en InnoDB SIN bloquear
                         las tablas (no frena la operacion en produccion).
  --routines           : incluye procedimientos y funciones almacenadas.
  --triggers           : incluye los triggers de las tablas.
  --databases          : incluye 'CREATE DATABASE / USE' en el dump, para que
                         la restauracion recree la BD si no existe.
"""

import os
import subprocess
import sys
from datetime import datetime, timedelta

# ----------------------------------------------------------------------
# CONFIGURACION
# ----------------------------------------------------------------------
CONTAINER_NAME = "fleetsync_db"
DB_NAME        = "DBFLEETSYNC"
DB_USER        = "admin"
DB_PASSWORD    = "adminpass"
BACKUP_DIR     = "./respaldos"
RETENTION_DAYS = 7
# Si NO usas Docker (mysqldump local), pon USAR_DOCKER = False
USAR_DOCKER    = True


def construir_comando():
    """Arma el comando mysqldump, con o sin 'docker exec'."""
    dump = [
        "mysqldump",
        f"-u{DB_USER}", f"-p{DB_PASSWORD}",
        "--single-transaction",
        "--routines", "--triggers",
        "--databases", DB_NAME,
    ]
    if USAR_DOCKER:
        return ["docker", "exec", CONTAINER_NAME] + dump
    return dump


def crear_respaldo():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archivo = os.path.join(BACKUP_DIR, f"backup_{DB_NAME}_{ts}.sql")

    print(f"Generando respaldo en {archivo} ...")
    try:
        with open(archivo, "w", encoding="utf-8") as f:
            subprocess.run(
                construir_comando(),
                stdout=f,
                stderr=subprocess.PIPE,
                check=True,
                text=True,
            )
    except subprocess.CalledProcessError as e:
        print(f"ERROR en mysqldump: {e.stderr}")
        if os.path.exists(archivo):
            os.remove(archivo)   # no dejar respaldos a medias
        sys.exit(1)
    except FileNotFoundError:
        print("ERROR: comando no encontrado (revisa Docker / mysqldump en PATH).")
        sys.exit(1)

    # ---- Validacion del respaldo ----
    tam = os.path.getsize(archivo)
    if tam == 0:
        print("ERROR: el respaldo quedo vacio.")
        os.remove(archivo)
        sys.exit(1)

    with open(archivo, "r", encoding="utf-8", errors="ignore") as f:
        contenido_final = f.read()[-200:]
    if "Dump completed" not in contenido_final:
        print("ADVERTENCIA: no se encontro el marcador 'Dump completed'. "
              "El respaldo podria estar incompleto.")
    else:
        print("Validacion OK: marcador 'Dump completed' presente.")

    print(f"Respaldo creado: {archivo} ({tam / 1024:.2f} KB)")
    return archivo


def aplicar_retencion():
    """Borra respaldos mas antiguos que RETENTION_DAYS."""
    corte = datetime.now() - timedelta(days=RETENTION_DAYS)
    borrados = 0
    for nombre in os.listdir(BACKUP_DIR):
        if nombre.startswith(f"backup_{DB_NAME}_") and nombre.endswith(".sql"):
            ruta = os.path.join(BACKUP_DIR, nombre)
            if datetime.fromtimestamp(os.path.getmtime(ruta)) < corte:
                os.remove(ruta)
                borrados += 1
                print(f"Eliminado por retencion (>{RETENTION_DAYS} dias): {nombre}")
    return borrados


if __name__ == "__main__":
    crear_respaldo()
    n = aplicar_retencion()
    print(f"Proceso finalizado. {n} respaldo(s) antiguo(s) eliminado(s).")

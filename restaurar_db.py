#!/usr/bin/env python3
"""
FleetSync - Restauracion de un respaldo .sql sobre DBFLEETSYNC.

Uso:
    python restaurar_db.py ./respaldos/backup_DBFLEETSYNC_AAAAMMDD_HHMMSS.sql

Reproduce el comando equivalente:
    docker exec -i fleetsync_db mysql -uadmin -padminpass < archivo.sql

Como el dump se genero con --databases, el propio archivo recrea la BD
y sus tablas si no existen, luego reinserta todos los datos.
"""

import subprocess
import sys

CONTAINER_NAME = "fleetsync_db"
DB_USER        = "admin"
DB_PASSWORD    = "adminpass"
USAR_DOCKER    = True


def restaurar(archivo):
    cmd = ["mysql", f"-u{DB_USER}", f"-p{DB_PASSWORD}"]
    if USAR_DOCKER:
        cmd = ["docker", "exec", "-i", CONTAINER_NAME] + cmd

    print(f"Restaurando desde {archivo} ...")
    with open(archivo, "r", encoding="utf-8") as f:
        proc = subprocess.run(cmd, stdin=f, stderr=subprocess.PIPE, text=True)

    if proc.returncode != 0:
        print(f"ERROR al restaurar: {proc.stderr}")
        sys.exit(1)
    print("Restauracion completada correctamente.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python restaurar_db.py <archivo.sql>")
        sys.exit(1)
    restaurar(sys.argv[1])

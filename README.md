

## ¿Qué hay dentro del proyecto?

Archivos que trabajan juntos:

```
gestionviajes/
├── docker-compose.yml   → levanta MySQL en un contenedor
├── init.sql             → crea las 6 tablas
├── cargar_datos.py      → llena la base con datos falsos pero realistas
├── backup_db.py         → hace el respaldo y borra los viejos
├── restaurar_db.py      → restaura desde un respaldo
├── capturas/            → mis pantallazos de cada paso
└── respaldos/           → aquí caen los archivos .sql del respaldo
```

Para esto usé **Docker Compose**, **MySQL 8.0**, **Python con Faker** (para inventar
nombres, correos, placas, etc.) y **mysqldump** para los respaldos.

---

## Cómo pensé las tablas (y por qué)

Antes de tocar código me senté a pensar qué cosas existen en una empresa de
entregas. Salió esto: un **conductor** maneja un **vehículo**, que sale de un
**centro de distribución** y le lleva un paquete a un **cliente**. Cada entrega
va dejando un rastro de **eventos** (se creó, se recogió, va en camino, se entregó…).

De ahí salieron mis 6 tablas:

```mermaid
erDiagram
    CONDUCTOR ||--o{ VEHICULO : conduce
    VEHICULO  ||--o{ ENTREGA  : realiza
    CLIENTE   ||--o{ ENTREGA  : recibe
    CENTRO_DISTRIBUCION ||--o{ ENTREGA : origina
    ENTREGA   ||--o{ EVENTO_ENTREGA : "deja rastro"
```

Y la lógica de cada una, en cristiano:

- **conductor** → las personas que manejan. El correo y la licencia son únicos
  porque no puede haber dos conductores con la misma licencia.
- **vehiculo** → las motos, furgonetas y camiones. La placa es única. Puede estar
  sin conductor asignado, por eso ese campo se permite vacío.
- **centro_distribucion** → los almacenes desde donde salen los paquetes. Guardo
  latitud y longitud para ubicarlos en el mapa.
- **cliente** → quien recibe el paquete, también con su ubicación.
- **entrega** → el corazón del sistema. Conecta al cliente, el centro y el
  vehículo, y guarda fechas, peso, costo y en qué estado va.
- **evento_entrega** → la "historia" de cada entrega, paso por paso.

**Lo importante: las tablas están conectadas y se cuidan entre sí.** Por ejemplo,
si borro un cliente se borran sus entregas (no tienen sentido sin él); pero si
quito un conductor, su vehículo no desaparece, solo queda libre; y un centro con
entregas no se puede borrar, para no perder el historial. Eso lo logré con las
claves foráneas, y las verifiqué directo en la base:

```
entrega.cliente_id    → cliente              (si se borra el cliente → CASCADE)
entrega.centro_id     → centro_distribucion  (no deja borrar → RESTRICT)
entrega.vehiculo_id   → vehiculo             (queda en nulo → SET NULL)
vehiculo.conductor_id → conductor            (queda en nulo → SET NULL)
evento_entrega.entrega_id → entrega          (se borra junto → CASCADE)
```

---

## Manos a la obra: levantando todo

### 1. Prender la base de datos

Con un solo comando Docker arma el contenedor y crea las tablas solo:

```cmd
docker compose up -d
```

![Levantando el contenedor con Docker](capturas/paso1.png)

### 2. Revisar que esté sana

Esperé a que dijera `healthy` (tarda unos segundos en arrancar del todo):

```cmd
docker compose ps
```

![El contenedor en estado healthy](capturas/paso2.png)

### 3. Ver que las 6 tablas existan

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SHOW TABLES;"
```

![Las 6 tablas creadas](capturas/paso3.png)

### 4. Instalar lo que necesita Python

```cmd
pip install faker mysql-connector-python
```

![Instalando las librerías de Python](capturas/paso4.png)

### 5. Llenar la base con datos

Aquí es donde se pone divertido. El script inventa cientos de registros
coherentes (los clientes quedan repartidos cerca de su centro, las fechas tienen
sentido, etc.):

```cmd
python cargar_datos.py
```

Me cargó **40 conductores, 35 vehículos, 6 centros, 300 clientes, 800 entregas
y más de 2.600 eventos** de rastreo.

![Carga de datos completada](capturas/paso5.png)

### 6. Comprobar que sí entraron

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SELECT COUNT(*) AS entregas FROM entrega; SELECT COUNT(*) AS eventos FROM evento_entrega;"
```

![Conteo de filas cargadas](capturas/paso6.png)

---

## El respaldo: cómo funciona por dentro

Esta parte me pareció la más interesante. El script `backup_db.py` hace tres cosas:

**1. Saca la copia.** Le pide a MySQL (dentro del contenedor) que vuelque toda la
base a un archivo `.sql`. Por dentro corre algo así:

```
docker exec fleetsync_db mysqldump -uadmin -padminpass --single-transaction --routines --triggers --databases DBFLEETSYNC
```

¿Y esos flags raros qué hacen?
- `--single-transaction` → saca la "foto" sin congelar la base, así no se frena el
  trabajo mientras se respalda (clave en un sistema real).
- `--routines` y `--triggers` → no se olvida de los procedimientos ni los triggers.
- `--databases` → incluye el "crear base de datos" dentro del archivo, para poder
  reconstruirla desde cero si hiciera falta.

**2. Revisa que la copia sirva.** No basta con generar el archivo: el script
comprueba que no esté vacío y que termine con la marca `Dump completed` que pone
mysqldump al final. Si algo salió mal, borra el archivo a medias.

**3. Limpia lo viejo.** Tiene una regla de retención de **7 días**: cualquier
respaldo más viejo que eso lo borra automáticamente, para que el disco no se
llene de copias antiguas.

Lo corrí así:

```cmd
python backup_db.py
```

Me generó un archivo de unos 390 KB y me confirmó la validación.

![Respaldo creado y validado](capturas/paso7.png)

Y ahí quedó, dentro de la carpeta `respaldos/`:

```cmd
dir respaldos\
```

![El archivo de respaldo en su carpeta](capturas/paso8.png)

---

## La prueba de fuego: romper y recuperar 🔥

Un respaldo no sirve de nada si nunca lo pruebas. Así que hice lo más bruto:
**borré una tabla entera a propósito** para ver si la podía recuperar.

Primero conté cuántas filas tenía y la eliminé:

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SELECT COUNT(*) FROM evento_entrega;"
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "DROP TABLE evento_entrega; SHOW TABLES;"
```

Aquí se ve el "antes": la tabla tenía 2.619 filas y, tras borrarla, quedan solo
5 tablas (ya no aparece `evento_entrega`):

![Tabla borrada: quedan solo 5 tablas](capturas/paso9.png)

Después la recuperé desde el respaldo:

```cmd
docker exec -i fleetsync_db mysql -uadmin -padminpass < respaldos\backup_DBFLEETSYNC_20260607_213135.sql
```

Y al revisar de nuevo… ¡volvió completita, con sus 2.619 filas!

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SHOW TABLES; SELECT COUNT(*) FROM evento_entrega;"
```

![Tabla recuperada: las 6 tablas de vuelta](capturas/paso10.png)

Funcionó porque el archivo de respaldo trae las instrucciones para volver a crear
la tabla y meterle todos los datos otra vez. Fue muy satisfactorio ver el número
volver a su lugar.

---

## Las cosas que se me rompieron en el camino 🐛

No todo salió a la primera. Estos fueron mis tropiezos y cómo los arreglé:

- **"no configuration file provided"** al correr `docker compose up -d`. Resulta
  que estaba en una carpeta donde no estaban los archivos del proyecto. Los moví
  todos juntos a la misma carpeta y listo.
- **Editaba `init.sql` y los cambios no aparecían.** Aprendí que ese archivo solo
  se ejecuta la primera vez que se crea la base. Para forzarlo hay que reiniciar
  desde cero con `docker compose down -v` y volver a levantar.
- **Comandos de PowerShell que no servían en CMD.** Cosas como `Get-Content` o
  `Copy-Item` no existen en CMD; ahí se usa `<` para redirigir y `copy` para copiar.
- **Correos y placas repetidos** al generar muchos datos. Lo solucioné pidiéndole
  a Faker que generara valores únicos.
- **Acentos y la ñ se veían raros.** Se arregló poniendo la base de datos en
  `utf8mb4`.

---

## El respaldo final, con mi nombre

Por último renombré mi respaldo para la entrega:

```cmd
copy respaldos\backup_DBFLEETSYNC_20260607_213135.sql respaldos\LuisDiaz_FleetSync_backup.sql
```

---

## Lo que me llevo de todo esto

**Sobre la relación entre el diseño de las tablas y los datos:**
Me di cuenta de que un buen diseño no solo guarda datos, los *protege*. Las reglas
que puse (campos únicos, estados cerrados, claves foráneas) hicieron que fuera
casi imposible meter información incoherente. Diseñar bien al principio me ahorró
muchos problemas después.

**Cómo cambiaría las cosas si esto creciera a millones de registros:**
Lo que hice está bien para un laboratorio, pero a gran escala tendría que insertar
los datos por lotes (no de uno en uno), partir las tablas grandes por fecha y
agregar más índices. Y el respaldo en `.sql` ya no aguantaría: usaría copias
incrementales y las guardaría en la nube, no en mi disco.

**Por qué los respaldos automáticos importan tanto en el mundo real:**
Porque los accidentes pasan cuando menos los esperas, y confiar en que alguien
"se acuerde" de hacer la copia es un error. Automatizarlos, validarlos y probar
que de verdad se pueden restaurar es lo que separa un respaldo de verdad de una
falsa sensación de seguridad. Esta práctica me lo dejó clarísimo.

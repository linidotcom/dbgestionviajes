

## ¿Qué hay dentro del proyecto?

Archivos para levantar el proyecto:

```
gestionviajes/
├── docker-compose.yml   → levanta MySQL en un contenedor
├── init.sql             → crea las 6 tablas
├── cargar_datos.py      → llena la base con datos
├── backup_db.py         → hace los respaldos
├── restaurar_db.py      → restaura desde un respaldo
├── capturas/            → mis fotos de evidencia
└── respaldos/           → archivos de respaldo
```

Para esto usé **Docker Compose**, **MySQL 8.0**, **Python con Faker** y **mysqldump** para los respaldos.

---

## Cómo pensé las tablas

Primero pensé que cosas hay en una empresa y su flujo de trabajo, por lo que pensé que un **conductor** maneja un **vehículo**, que sale de un
**centro de distribución** y le lleva un paquete a un **cliente** y cada entrega
va dejando un rastro de **eventos**.

De ahí salieron mis 6 tablas:

```mermaid
erDiagram
    CONDUCTOR ||--o{ VEHICULO : conduce
    VEHICULO  ||--o{ ENTREGA  : realiza
    CLIENTE   ||--o{ ENTREGA  : recibe
    CENTRO_DISTRIBUCION ||--o{ ENTREGA : origina
    ENTREGA   ||--o{ EVENTO_ENTREGA : "deja rastro"
```

Y la lógica de cada una:

- **conductor** → las personas que manejan. El correo y la licencia son únicos
  porque no puede haber dos conductores con la misma licencia
- **vehiculo** → las motos, furgonetas y camiones. La placa es única y puede estar
  sin conductor asignado, por eso ese campo se permite vacío
- **centro_distribucion** → los almacenes desde donde salen los paquetes. Guardo
  latitud y longitud para ubicarlos en el mapa
- **cliente** → quien recibe el paquete, también con su ubicación
- **entrega** → Conecta al cliente, el centro y el
  vehículo, y guarda fechas, peso, costo y en qué estado van
- **evento_entrega** → el historial de cada entrega, paso por paso

**Las tablas están conectadas entre sí.** Por ejemplo,
si borro un cliente se borran sus entregas, pero si
quito un conductor su vehículo no desaparece, solo queda libre y un centro con
entregas no se puede borrar para no perder el historial

```
entrega.cliente_id    → cliente              
entrega.centro_id     → centro_distribucion  
entrega.vehiculo_id   → vehiculo             
vehiculo.conductor_id → conductor           
evento_entrega.entrega_id → entrega          
```

---

### 1. Prender la base de datos

Con un solo comando Docker se crea el contenedor y  las tablas solo:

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

El script inventa cientos de registros

```cmd
python cargar_datos.py
```

Me cargó 40 conductores, 35 vehículos, 6 centros, 300 clientes, 800 entregas
y más de 2.600 eventos de rastreo.

![Carga de datos completada](capturas/paso5.png)

### 6. Comprobar que sí entraron

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SELECT COUNT(*) AS entregas FROM entrega; SELECT COUNT(*) AS eventos FROM evento_entrega;"
```

![Conteo de filas cargadas](capturas/paso6.png)

---

## El respaldo: cómo funciona por dentro

El script `backup_db.py` hace tres cosas:

**1. Saca la copia.** Le pide a MySQL que pase toda la
base a un archivo `.sql`. Por dentro corre algo así:

```
docker exec fleetsync_db mysqldump -uadmin -padminpass --single-transaction --routines --triggers --databases DBFLEETSYNC
```

¿Y esos flags raros qué hacen?
- `--single-transaction` → saca la "foto" sin congelar la base, así no se frena el
  trabajo mientras se respalda.
- `--routines` y `--triggers` → no se olvida de los procedimientos ni los triggers.
- `--databases` → incluye el "crear base de datos" dentro del archivo, para poder
  hacerla  desde cero si hiciera falta.

**2. Revisisón.** No basta con generar el archivo: el script
comprueba que no esté vacío y que termine con la marca `Dump completed` que pone
mysqldump al final, si algo salió mal, borra el archivo

**3. Limpia lo viejo.** Tiene una regla de 7 días, cualquier
respaldo más viejo que eso lo borra automáticamente
Lo corrí así:

```cmd
python backup_db.py
```

Me generó un archivo y me confirmó la validación.

![Respaldo creado y validado](capturas/paso7.png)

Y ahí quedó, dentro de la carpeta `respaldos/`:

```cmd
dir respaldos\
```

![El archivo de respaldo en su carpeta](capturas/paso8.png)

---

## Recuperación

Borré una tabla entera para ver si la podía recuperar.

Primero conté cuántas filas tenía y la eliminé:

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SELECT COUNT(*) FROM evento_entrega;"
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "DROP TABLE evento_entrega; SHOW TABLES;"
```

Aquí se ve el antes, la tabla tenía 2.619 filas y, tras borrarla, quedan solo
5 tablas (no aparece `evento_entrega`):

![Tabla borrada: quedan solo 5 tablas](capturas/paso9.png)

Después la recuperé desde el respaldo:

```cmd
docker exec -i fleetsync_db mysql -uadmin -padminpass < respaldos\backup_DBFLEETSYNC_20260607_213135.sql
```

Y al revisar la tabla habia vuelto

```cmd
docker exec -it fleetsync_db mysql -uadmin -padminpass DBFLEETSYNC -e "SHOW TABLES; SELECT COUNT(*) FROM evento_entrega;"
```

![Tabla recuperada: las 6 tablas de vuelta](capturas/paso10.png)

Funcionó porque el archivo de respaldo trae las instrucciones para volver a crear
la tabla y meterle todos los datos otra vez.
---

## Las cosas que se me rompieron

No todo me salió bien s la primera 

- **"no configuration file provided"** al correr `docker compose up -d`. Resulta
  que estaba en una carpeta donde no estaban los archivos del proyecto entonces los moví
  todos juntos a la misma carpeta y listo.
- **Editaba `init.sql` y los cambios no aparecían.** Aprendí que ese archivo solo
  se ejecuta la primera vez que se crea la basey para forzarlo hay que reiniciar
  desde cero con `docker compose down -v` y volver a levantar.
- **Correos y placas repetidos** al generar muchos datos lo solucioné generando valores únicos.

--

## El respaldo final, con mi nombre

Por último renombré mi respaldo para la entrega:

```cmd
copy respaldos\backup_DBFLEETSYNC_20260607_213135.sql respaldos\LuisDiaz_FleetSync_backup.sql
```

---

## Lo que me llevo de todo esto

**Sobre la relación entre el diseño de las tablas y los datos:**
Me di cuenta de que un buen diseño no solo guarda datos, sino que los protege, las reglas
que puse hicieron que fuera muy complicado meter información incoherente, diseñar bien al principio ahorra
muchos problemas después (lo digo por experiencia propia).

**Cómo cambiaría las cosas si esto creciera a millones de registros:**
A gran escala tendría que insertar los datos por lotes, partir las tablas grandes por fecha y
agregar más índices.

**Por qué los respaldos automáticos importan tanto en el mundo real:**
Porque los accidentes pasan cuando menos los esperas, automatizarlos, validarlos y probar
que de verdad se pueden restaurar es algo que ahorra muchas cosas.

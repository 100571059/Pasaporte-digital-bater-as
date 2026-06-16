# Herramienta TFM - Trazabilidad digital de baterías

Prototipo académico para registrar baterías de vehículo eléctrico, almacenar datos de primera vida, calcular SoH en Python, aplicar reglas de decisión desde Excel, realizar una verificación económica y generar un pasaporte digital con QR.

## 1. Instalación local

```bash
pip install -r requirements.txt
```

Los Excel de reglas y economía ya están incluidos en la carpeta `data/`:

```text
data/decision_rules.xlsx
data/economic_assumptions.xlsx
```

Si se borran o quieres regenerarlos:

```bash
python create_decision_rules_excel.py
python create_economic_assumptions_excel.py
```

## 2. Arranque local

```bash
uvicorn main:app --reload
```

Rutas principales:

```text
http://127.0.0.1:8000/       Estado de la API
http://127.0.0.1:8000/docs   Swagger técnico
http://127.0.0.1:8000/app    Interfaz de usuario
```

Si vienes de una versión anterior y hay errores de tablas, borra `battery_system.db` y vuelve a arrancar la API.

## 3. Flujo recomendado de uso

1. Registrar o seleccionar una batería.
2. Registrar datos de primera vida.
3. Registrar incidencias si existen.
4. Calcular SoH con el modelo NMC integrado en Python.
5. Ejecutar la decisión técnica y la verificación económica.
6. Generar pasaporte digital y QR.
7. Consultar el pasaporte desde la URL pública.

## 4. Interfaz web `/app`

La interfaz web está pensada para usuarios no técnicos. Incluye:

- listado visual de baterías registradas;
- selección de batería activa;
- formularios con etiquetas y ayudas;
- mensajes de resultado no técnicos;
- detalles técnicos ocultos en desplegables;
- tabla de comparación económica;
- generación de pasaporte y QR.

## 5. Pasaporte digital

El endpoint público:

```text
/passport/{public_token}
```

muestra una vista HTML ordenada del pasaporte digital. También existe una versión JSON para depuración:

```text
/passport/{public_token}/json
```

## 6. QR y Render

El QR utiliza la variable `BASE_URL`.

En local, si no se define nada, usa:

```text
http://127.0.0.1:8000
```

En Render debes crear una variable de entorno:

```text
BASE_URL=https://nombre-de-tu-servicio.onrender.com
```

Importante: después de cambiar `BASE_URL`, hay que redeplegar y generar un QR nuevo. Los QR antiguos no se actualizan solos.

## 7. Despliegue en Render

Comando de construcción:

```bash
pip install -r requirements.txt
```

Comando de arranque:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

El paquete incluye `Procfile` y `render.yaml` como apoyo.

## 8. Archivos principales

- `main.py`: API, rutas de interfaz, pasaporte y QR.
- `database.py`: creación de tablas SQLite.
- `soh_engine.py`: cálculo SoH NMC en Python.
- `decision_engine.py`: reglas técnicas desde Excel y filtro económico.
- `economics_engine.py`: cálculo económico y selección entre rutas técnicamente viables.
- `templates/index.html`: interfaz de usuario.
- `templates/passport.html`: vista pública HTML del pasaporte.
- `static/app.js`: lógica de la interfaz.
- `static/style.css`: estilos visuales.
- `data/decision_rules.xlsx`: reglas técnicas.
- `data/economic_assumptions.xlsx`: supuestos económicos.

## 9. Nota sobre SQLite

SQLite es suficiente para el prototipo académico y para una demo. En una implantación real en nube, la base de datos debería migrarse a PostgreSQL u otro sistema persistente.

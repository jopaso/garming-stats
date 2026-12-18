# Endurance HQ

Aplicación personal para un triatlón de media distancia. En el móvil muestra el día (entreno, nutrición, recuperación y forma), el historial de Garmin, la salud, el rendimiento y el plan que publica el Nutricionista. En el portátil las mismas tarjetas pasan a varias columnas.

La interfaz está en español. El objetivo de ejemplo del modo demostración es el Vihalf (Vitoria, 5 de junio de 2027), con un atleta ficticio llamado Casey. Ese modo no usa datos reales.

## Qué hay en el repositorio

Solo código. No hay actividades, GPX, tokens de Garmin, planes de nutrición ni ajustes personales (FTP, FC máxima, zonas, peso). Todo eso vive en una base SQLite dentro de un volumen de Docker, fuera de git.

```
endurance-hq/
├── src/                  web React (Vite, Tailwind, Recharts, Leaflet)
├── api/                  API FastAPI
├── fetch/                sync de Garmin y planificador
├── deploy/               nginx y entrypoint
├── Dockerfile            web (nginx) y api (Python), multi-arquitectura
├── docker-compose.yml    web + api + sync, volumen para la base
└── .env.example          plantilla, sin valores reales
```

## Arquitectura

```
Garmin Connect ──► sync (cada 15 min actividades, 7:00 y 21:00 salud)
Bot Nutricionista ──► PUT /api/v1/nutrition/plans/{fecha}
                              │
                              ▼
                     SQLite en el volumen
                              │
                              ▼
                     API FastAPI ──► web React (PWA)
```

En la Raspberry todo corre con Docker Compose. No hace falta abrir puertos a internet: se entra por la VPN (Tailscale o WireGuard), igual que con el proyecto anterior.

| Pieza | Tecnología |
| --- | --- |
| Web | React 19, Vite, Tailwind 4, Recharts, Leaflet, Zustand, react-router |
| API | FastAPI, SQLite |
| Sync | Python, `garminconnect`, tokens en el volumen |
| Imágenes | `node`, `python` y `nginx` oficiales, con variante linux/arm64 |

La carga (TSS, CTL de 42 días, ATL de 7 días, TSB) se calcula en el servidor para que todos los dispositivos vean lo mismo. Si Garmin ya trae TSS, se respeta. Si no, se estima con potencia, ritmo umbral o TRIMP, con los umbrales guardados en Ajustes.

## Desarrollo local

Hace falta Python 3.12 y Node 22.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r api/requirements-dev.txt -r fetch/requirements.txt
cp .env.example .env
```

Para ver las pantallas sin cuenta de Garmin, en `.env`:

```bash
DEMO_SEED=1
DATABASE_PATH=data/endurance.db
NUTRITION_API_KEY=clave-de-prueba
```

`DEMO_SEED=1` solo rellena la base si está vacía, con el atleta ficticio. En la Raspberry debe quedar en `0`.

```bash
uvicorn api.app.main:app --reload --port 8000
npm install
npm run dev
```

La web queda en `http://127.0.0.1:5173` y llama a la API por el proxy de Vite. La documentación OpenAPI está en `http://127.0.0.1:8000/api/docs`.

Tests de la API:

```bash
pytest
```

Build del frontend:

```bash
npm run build
```

## Despliegue en la Raspberry Pi

Raspberry Pi OS de 64 bits, Docker y Docker Compose. Se construye en la propia Pi para obtener imágenes ARM64. Las bases (`node:22-bookworm-slim`, `python:3.12-slim-bookworm`, `nginx:1.27-alpine`) publican esa arquitectura.

1. Copia el repositorio a la Pi (por git). No copies un `.env` de otra máquina con secretos en el repo: créalo allí.

```bash
git clone <url-del-repo> endurance-hq
cd endurance-hq
cp .env.example .env
```

2. Edita `.env` en la Pi:

- `GARMIN_EMAIL` y `GARMIN_PASSWORD`
- `NUTRITION_API_KEY`: una clave larga y aleatoria. Solo autoriza a leer, crear y borrar planes de nutrición
- `DEMO_SEED=0`
- `TZ=Europe/Madrid`
- Opcional: `GOAL_RACE_NAME`, `GOAL_RACE_DATE`, `GOAL_RACE_LOCATION` si quieres el objetivo desde el primer arranque. Si los dejas vacíos, se configuran en Ajustes

3. Construye y arranca:

```bash
docker compose up -d --build
```

Eso levanta tres servicios sobre el volumen `endurance-data` (la base, los tokens de Garmin, los GPX y las copias):

| Servicio | Función | Puerto |
| --- | --- | --- |
| `web` | nginx con la PWA y el proxy `/api` | `${WEB_PORT:-8080}` |
| `api` | FastAPI | solo red interna |
| `sync` | actividades cada 15 min, salud a las 7:00 y a las 21:00 | ninguno |

Abre `http://<ip-de-la-pi>:8080` desde un dispositivo que esté en la VPN. En el móvil, el navegador puede instalarla como aplicación (manifiesto y service worker).

4. La primera vez Garmin suele pedir un código de doble factor. Los tokens quedan en el volumen y los siguientes sync no lo piden. Si el arranque automático falla por MFA, lanza el sync a mano (apartado siguiente), entra el código y reinicia el planificador:

```bash
docker compose restart sync
```

5. Entra en **Ajustes** y guarda FTP, FC máxima, FC umbral, ritmos y peso. Esos valores no van en el código ni en `localStorage`: se escriben en la base.

### Copias de la base

El planificador deja una copia diaria en `/data/backups` dentro del volumen y conserva 14. La tarjeta SD de la Pi es un único punto de fallo: copia esa carpeta a otro disco de vez en cuando.

```bash
mkdir -p "$HOME/copias-endurance"
docker compose cp sync:/data/backups "$HOME/copias-endurance"
```

## Variables de entorno

| Variable | Uso |
| --- | --- |
| `GARMIN_EMAIL`, `GARMIN_PASSWORD` | Primera sesión. No se imprimen en el registro |
| `GARMIN_MFA_CODE` | Código de un solo uso, solo si Garmin lo pide en ese arranque. Vacíalo después |
| `GARMIN_TOKEN_DIR` | Carpeta de tokens. En Docker es `/data/garmin` |
| `NUTRITION_API_KEY` | Cabecera `X-API-Key` del bot |
| `DATABASE_PATH` | Archivo SQLite. En Docker es `/data/endurance.db` |
| `TZ` | Zona horaria de las fechas. `Europe/Madrid` |
| `SYNC_INTERVAL_SECONDS` | Periodo de actividades. Por defecto 900 |
| `HEALTH_SYNC_HOURS` | Horas locales de la salud. Por defecto `7,21` |
| `DEMO_SEED` | `1` solo en local, con la base vacía |
| `WEB_PORT` | Puerto publicado por nginx. Por defecto 8080 |
| `GOAL_RACE_NAME`, `GOAL_RACE_DATE`, `GOAL_RACE_LOCATION` | Objetivo inicial, opcional |

`.gitignore` excluye `.env`, `data/`, `*.db`, `*.gpx`, tokens y copias.

## Sync de Garmin a mano

Desde la carpeta del proyecto, con el compose ya construido:

```bash
docker compose run --rm sync python -m fetch.sync
```

Solo salud, o solo actividades desde una fecha:

```bash
docker compose run --rm sync python -m fetch.sync --scope health --health-days 60
docker compose run --rm sync python -m fetch.sync --since 2026-01-01
```

Si la cuenta tiene verificación en dos pasos y todavía no hay tokens:

```bash
docker compose run --rm sync python -m fetch.sync --mfa-code 123456
```

O, con un terminal interactivo:

```bash
docker compose run --rm -it sync python -m fetch.login
```

El código es de un solo uso. También puedes escribirlo en el archivo `/data/garmin/mfa_code` dentro del volumen y volver a lanzar el sync: el proceso lo lee y lo borra. No lo dejes en el repositorio.

Sin Docker, con el entorno virtual activado y el `.env` cargado:

```bash
python -m fetch.sync
python -m fetch.login
```

Desde la pantalla Ajustes, **Sincronizar Garmin ahora** llama a `POST /api/v1/sync` en la red local. Esa ruta no acepta la clave del Nutricionista.

El sync guarda actividades, parciales, zonas de FC, una ruta simplificada y el GPX en el volumen. La salud incluye sueño (profundo, REM, ligero), HRV, Body Battery, FC en reposo, estrés, pasos, peso, VO2max y estado de entrenamiento, en la medida en que Garmin los devuelva. Los entrenos planificados se leen del calendario de Garmin (ahí es donde acaba lo que TrainingPeaks sincroniza).

## API de nutrición

Versión `/api/v1`. JSON en UTF-8. Fechas `AAAA-MM-DD` y horas `HH:MM` en hora local. La clave va en la cabecera, nunca en la URL.

| Método | Ruta | Quién | Respuesta |
| --- | --- | --- | --- |
| `PUT` | `/api/v1/nutrition/plans/{fecha}` | Bot, con clave | 201 si es nuevo, 200 si reemplaza. Idempotente |
| `POST` | `/api/v1/nutrition/plans` | Bot, con clave | Igual, la fecha va en el JSON |
| `GET` | `/api/v1/nutrition/plans/{fecha}` | Web, en la red local | 200 o 404 |
| `GET` | `/api/v1/nutrition/plans?from=&to=` | Web | Lista, máximo 62 días |
| `DELETE` | `/api/v1/nutrition/plans/{fecha}` | Bot, con clave | 204 o 404 |
| `GET` | `/api/v1/health` | Cualquiera en la red | `{status, version}` |

La clave no puede leer actividades, salud ni ajustes: si se envía en esas rutas, la API responde 403. Sin clave, o con una clave incorrecta, las escrituras de nutrición responden 401. Un cuerpo de más de 64 KB responde 413. La validación que no se cumple responde 422 con `details`. Los desajustes de kcal frente a los macros, o de la suma de las comidas, no bloquean: vuelven en `warnings`.

Se aceptan planes de hasta 14 días hacia atrás y 14 hacia delante. `cho_g_per_kg` tiene que cuadrar con `cho_g / body_weight_kg` con un margen de 0,2. El peso va de 30 a 200 kg. Los campos desconocidos se ignoran.

Ejemplo:

```bash
curl -sS -X PUT "http://127.0.0.1:8080/api/v1/nutrition/plans/2026-12-14" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $NUTRITION_API_KEY" \
  -d '{
    "date": "2026-12-14",
    "body_weight_kg": 72.4,
    "totals": {"kcal": 3010, "cho_g": 450, "cho_g_per_kg": 6.2, "protein_g": 145, "fat_g": 70},
    "meals": [
      {"time": "08:00", "type": "meal", "name": "Desayuno", "cho_g": 200, "protein_g": 30, "fat_g": 15, "foods": "Avena y fruta"},
      {"time": "14:00", "type": "meal", "name": "Comida", "cho_g": 150, "protein_g": 70, "fat_g": 30, "foods": "Arroz y legumbres"},
      {"time": "21:00", "type": "meal", "name": "Cena", "cho_g": 100, "protein_g": 45, "fat_g": 25, "foods": "Pasta y huevo"}
    ],
    "sessions": [
      {"title": "Rodaje", "sport": "run", "start": "09:30", "duration_min": 50, "cho_per_hour_g": 0, "water_ml": 400, "sodium_mg": 200}
    ],
    "hydration": {"daily_target_l": 3.0, "sodium_mg": 1000},
    "source": "nutricionista-bot",
    "schema_version": "1.0"
  }'
```

La app solo muestra el plan. No hay registro de comidas ni casillas para marcar lo tomado. Si una actividad de Garmin trae carbohidratos o líquido consumidos, el fueling de esa sesión enseña el dato real junto al objetivo.

Conectar el bot a la Raspberry (VPN y entrega de la clave) queda para después del despliegue. Hasta entonces la API se prueba con curl, como arriba.

## Hecho y pendiente

Hecho, fase 0 y MVP:

- Repo con solo código base, `.env.example` y `.gitignore` de datos, volúmenes y secretos
- SQLite en volumen, API v1 y OpenAPI en `/api/docs`
- Sync de actividades (parciales, zonas, ruta, GPX) y de salud diaria, con tokens y MFA
- Planificador en Docker y sync manual
- API de nutrición según el contrato (sin `GET /api/v1/training/sessions`)
- Pantallas Hoy, Actividades, detalle, Salud, Nutrición y Ajustes
- PWA (manifiesto, iconos, service worker)
- Compose con web, API y sync, imágenes multi-arquitectura
- Ajustes personales editables y guardados en la base

Hecho de la v2:

- Plan frente a hecho, leyendo el calendario de Garmin
- Rendimiento con CTL/ATL/TSB, historial de FTP, VO2max y zonas de potencia
- Camino al objetivo (fases, volumen, sesiones clave)
- Fueling real cuando la actividad trae el dato
- Vista de portátil con barra lateral y columnas

Pendiente:

- Dar al bot del Nutricionista acceso de red a la Pi y la clave (después del despliegue, y solo si lo pides)
- v3: avisos de carga alta o HRV baja, desacople FC/ritmo, informes del bot analista dentro de cada actividad y exportar a PDF
- Comprobar en la Pi real que las ruedas de `garminconnect` instalan en ARM64. Las imágenes base sí publican arm64; el README del proyecto anterior ya pedía 64 bits por `curl_cffi`

## Pantallas

La navegación del móvil tiene cinco pestañas: Hoy, Entrenos, Salud, Nutrición y Más. Dentro de Más están Rendimiento, Camino al Vihalf, Análisis y Ajustes. En el portátil esa lista pasa a la barra lateral.

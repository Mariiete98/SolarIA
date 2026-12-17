# Backend

> Autor: Paúl Cebrian (backend, datos e IA). Todo lo que se procesa son datos inventados: empresa ficticia, emails `@example.com`, sin envíos reales.

## 1. Stack

| Pieza | Para qué |
|---|---|
| **Python 3.12+** | Lenguaje del servidor |
| **FastAPI** | Framework web: define las rutas y sirve las plantillas |
| **SQLAlchemy 2** | ORM: habla con la base de datos en Python, sin SQL a mano |
| **Pydantic** | Valida las respuestas de Gemini: si el JSON no tiene la forma esperada, se reintenta |
| **google-genai SDK** | Llama a la API de Gemini. Solo se usa en `app/servicios/ia.py` |
| **SQLite / Postgres** | SQLite en local (fichero `solaria.db`); Postgres en la URL pública. Solo cambia `DATABASE_URL` |
| **pytest** | Tests automáticos. Nunca llaman a Gemini de verdad |

## 2. Estructura de ficheros

```
app/
  main.py              # Punto de entrada: crea la app, registra las rutas y el middleware
  modelos.py           # Tablas de la base de datos (SQLAlchemy)
  bd.py                # Conexión a la base de datos y función obtener_sesion()
  reloj.py             # ahora(): devuelve la hora actual; los tests la pueden sustituir (regla 12)
  rutas/
    contactos.py       # Rutas HTTP: inicio, formulario, ficha, responder, reintentar, reasignar
  servicios/
    ia.py              # Único fichero que llama a Gemini (regla 11)
    clasificador.py    # Agente Clasificador: extrae tipo, plazo e intención
    redactor.py        # Agente Redactor: prepara el borrador de respuesta
    traspaso.py        # Agente Traspaso: resume el historial en 5 líneas
    contactos.py       # Lógica de negocio: crear, puntuar, cola, reasignar, borrador
    puntuacion.py      # Calcula la puntuación y la temperatura con reglas de negocio
    pesos_puntuacion.py# Pesos y umbrales comentados (regla 1: explicables)
  plantillas/          # Ficheros HTML (Jinja2)
seed/
  cargar.py            # Carga 9 contactos ficticios para la demo
tests/
  conftest.py          # Fixtures: base de datos en memoria, cliente de prueba
  test_normas.py       # Vigila las reglas del proyecto (claves, Gemini, reloj, XSS…)
  test_ia.py           # Tests de los 3 agentes con respuestas simuladas de Gemini
  test_interfaz.py     # Tests de las páginas HTML
  test_puntuacion.py   # Tests de las reglas de puntuación
  test_contactos.py    # Tests de la lógica de contactos (cola, borrador, reasignar…)
```

## 3. Base de datos

Cinco tablas. Se crean al arrancar si no existen.

| Tabla | Qué guarda |
|---|---|
| `comerciales` | Los 8 comerciales del equipo (nombre, activo) |
| `contactos` | Datos del formulario + lo que extrae la IA + puntuación + estado |
| `interacciones` | Todo lo que pasa con un contacto: entrada, acuse, borrador, respuesta, traspaso |
| `ejecuciones_ia` | Cada llamada a Gemini: agente, entrada, salida, ok/error, duración. También las fallidas |
| `plantillas` | Textos base para el Redactor por tipo de cliente (o la genérica si no hay) |

**Columnas clave de `contactos`:**

| Columna | Qué es |
|---|---|
| `tipo_cliente` | Lo extrae el Clasificador (`unifamiliar`, `nave`, `piso`…) o `null` si no sabe |
| `plazo` | Plazo de compra (`este_mes`, `3_meses`, `6_meses`…) o `null` |
| `factura_mensual` | Euros al mes de luz (lo extrae la IA del mensaje) |
| `clasificado_por` | `ia` si lo clasificó Gemini, `manual` si no |
| `puntuacion` | 0–100; la calculan las reglas de `puntuacion.py` |
| `temperatura` | `caliente` (≥ 70), `templado` (40–69) o `frio` (< 40) |
| `estado` | `nuevo` mientras está en la cola; `respondido` cuando el comercial confirma |

**Tipos de interacción:**

| Tipo | Cuándo |
|---|---|
| `entrada` | El mensaje original del contacto |
| `acuse` | Respuesta automática simulada al guardar |
| `borrador_ia` | Texto que prepara el Redactor |
| `respuesta_enviada` | Cuando una persona confirma la primera respuesta |
| `traspaso` | Cuando se reasigna a otro comercial; incluye el resumen del Traspaso |

## 4. Los 3 agentes

Todos pasan por `ia.ejecutar()` en `app/servicios/ia.py`. Ese es el único fichero que llama al SDK de Gemini.

```
Formulario → clasificador.clasificar() → puntuar() → redactor.redactar() → ejecuciones_ia
Reasignar  → traspaso.resumir_traspaso() → interaccion "traspaso"
```

| Agente | Fichero | Recibe | Devuelve | Reintentos |
|---|---|---|---|---|
| **Clasificador** | `clasificador.py` | Mensaje del contacto | `tipo_cliente`, `plazo`, `factura_mensual`, `pide_visita`, `otro_presupuesto` | 1 reintento si el JSON llega roto |
| **Redactor** | `redactor.py` | Datos del contacto + plantilla | Borrador de texto | 1 reintento si el JSON llega roto |
| **Traspaso** | `traspaso.py` | Historial de interacciones | Resumen de 1 a 5 líneas | 1 reintento si el JSON llega roto |

**Reglas que aplica `ia.ejecutar()`:**
- Respuesta de Gemini validada con Pydantic. Si falla la validación: 1 reintento. Si falla por error de red o clave: sin reintento.
- Si un borrador o resumen trae cifras en euros o fechas que no estén en los datos del contacto, se rechaza (regla 2 del CLAUDE.md).
- Cada intento queda registrado en `ejecuciones_ia`, también los fallidos.
- Si falla: el contacto ya está guardado, se usa la plantilla fija, la ficha muestra un aviso y se puede reintentar desde `/contactos/{id}/reintentar_ia`.

## 5. Puntuación (reglas, no IA)

La puntuación la calcula `puntuacion.py` con pesos definidos en `pesos_puntuacion.py`. Nunca la decide Gemini.

Ejemplos de pesos:

| Factor | Puntos |
|---|---|
| Plazo `este_mes` | +35 |
| Tipo `unifamiliar` | +15 |
| Pide visita | +15 |
| Factura mensual > 150 € | +10 |
| Tiene otro presupuesto | +10 |
| Plazo `3_meses` | +20 |

La temperatura se fija al final: ≥ 70 → caliente, 40–69 → templado, < 40 → frío.

## 6. Flujo al guardar un contacto

1. `POST /contactos` recibe el formulario.
2. `contactos.validar()` comprueba campos (longitud, email `@example.com`, canal válido).
3. `crear_contacto()` guarda el contacto y llama a `puntuar()` con los datos del formulario.
4. Se añaden dos interacciones: `entrada` (mensaje) y `acuse` (texto fijo simulado).
5. Se hace `commit`: el contacto ya está a salvo aunque la IA falle.
6. `procesar_con_ia()`: Clasificador → si funciona, `puntuar()` otra vez con los datos extraídos → Redactor.
7. Se redirige a la ficha del contacto (`303 See Other`).

## 7. Variables de entorno

```
GEMINI_API_KEY=   # Clave de Google AI Studio. Sin ella, la IA falla pero la app funciona
GEMINI_MODEL=     # Modelo a usar (p. ej. gemini-2.5-flash-lite)
DATABASE_URL=     # Vacío → SQLite local. Con URL de Postgres → usa Postgres
```

El fichero `.env` solo se lee al arrancar. Si lo cambias, reinicia el servidor.

## 8. Seguridad

| Medida | Dónde |
|---|---|
| Sin `/docs` ni `/openapi.json` | `openapi_url=None` en `main.py` |
| Cabeceras de seguridad | Middleware en `main.py`: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` |
| Límites de longitud | `contactos.py`: nombre 100, email 120, mensaje 2000 |
| Texto del cliente escapado | Jinja2 escapa por defecto; el script de la oficina usa su propia función `esc()` |
| Emails solo inventados | Validación: solo acepta `@example.com` |
| Sin claves en el código | Todo en `.env`; Gemini solo se llama desde `ia.py` |
| Página de error HTML | Un 404 devuelve `error.html`, no JSON |
| **Sin CSRF** | No implementado. Es una limitación conocida |
| **Sin límite por IP** | No implementado. Es una limitación conocida |

## 9. Cómo arrancar

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copia .env.example como .env y rellena los valores
python -m seed.cargar   # carga los 9 contactos de demo
uvicorn app.main:app --reload
```

Comprobación rápida: http://127.0.0.1:8000/health debe devolver `{"estado": "ok"}`.

```bash
pytest   # nunca llama a Gemini de verdad
```

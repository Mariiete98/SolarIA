# SolarIA
> La herramienta que dice a los comerciales de SolarIA, una empresa de placas solares, a quién llamar primero y les prepara la respuesta.

**Simulación:** empresa y datos inventados. No se envía nada de verdad.

**Estado:** versión de entrega (17/12/2026). Lo marcado como *Pendiente* todavía no está hecho.

## 1. El cliente
SolarIA tiene 8 comerciales y recibe 600 contactos al año. Cada comercial usa su propio Excel.

### Problemas elegidos
| Problema | Qué hacemos | Está conseguido cuando |
|---|---|---|
| Contactos sin respuesta | Acuse inmediato, borrador de respuesta y alerta | Todo contacto de prueba tiene respuesta en menos de 5 min o una alerta visible |
| No se sabe a quién llamar primero | Cola ordenada con motivos | Quien quiere comprar este mes sale por encima de quien solo mira |
| Cada uno con su Excel (si da tiempo) | Historial compartido y resumen de traspaso | Otro comercial continúa sin preguntar a nadie |

### Dónde entra la IA
- Extraer del mensaje el tipo de cliente, el plazo y la intención.
- Preparar el borrador de la primera respuesta.
- Resumir el historial para el traspaso.

### Dónde no
- La puntuación y las alertas: son reglas que se pueden explicar y probar.
- El acuse inicial: es una plantilla fija.
- El envío: está simulado, y una persona confirma cada respuesta.

### Qué gana el cliente y cómo se mide
Los objetivos son supuestos nuestros, no datos reales.

| Medida | Objetivo |
|---|---|
| Contactos con primera respuesta en menos de 1 h | 95 % o más |
| Contactos sin atender tras 24 h | 0 |
| Primeras llamadas del día a contactos calientes | Más del 80 % |

## 2. El producto
*Pendiente: capturas.*

1. **Inicio:** una portada con el campo de paneles y la casa 3D (se encienden tantos paneles como contactos calientes hay en la cola), el estado de los tres agentes y la cola de a quién llamar.
2. **Nuevo contacto:** formulario de solicitud.
3. **Ficha:** el recorrido del contacto, datos, historial, borrador y actividad de la IA.

### Cómo se usa
1. En **Nuevo contacto**, escribe el nombre, un email `@example.com`, el mensaje y el canal (web, feria o anuncio).
2. Al guardar, se registra un acuse simulado. El Clasificador lee el mensaje, las reglas calculan la puntuación y el Redactor prepara un borrador. Después se abre la ficha.
3. En la **ficha**, arriba, el recorrido muestra en qué paso está el contacto: Llegó, Acuse enviado, Clasificado por la IA y Respondido. Solo se enciende lo que ha pasado de verdad. Debajo se ven los motivos de la puntuación, el borrador y lo que ha hecho cada agente. Si la IA ha fallado, sale un aviso y el botón **Reintentar IA**.
4. Cuando una persona confirma la respuesta, el contacto pasa a *respondido* y sale de la cola. El envío es simulado.
5. Con **Reasignar a**, el contacto pasa a otro comercial. La app sugiere el que tiene menos casos abiertos y el agente Traspaso deja un resumen del historial. La ficha muestra el último traspaso.
6. En **Inicio**, la cola ordena de mayor a menor puntuación (caliente 70 o más, templado de 40 a 69, frío menos de 40). Avisa de los contactos que llevan más de 24 horas sin respuesta.

## 3. Instalación
Comprobado en un clon limpio el 17/12/2026: instala, carga los datos, arranca y pasan los tests.

Requisitos: Python 3.12 o superior (los tests se ejecutan con 3.12 en GitHub y con 3.13 en local) y Git.

```bash
git clone URL_DEL_REPOSITORIO
cd CARPETA
python -m venv .venv
# Windows: .venv\Scripts\activate    Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copia .env.example como .env y rellena los valores
python -m seed.cargar
uvicorn app.main:app --reload
```

Abre http://127.0.0.1:8000 en el navegador.

| Variable | Para qué sirve | Valor |
|---|---|---|
| `GEMINI_API_KEY` | Clave de la IA | La tuya, de Google AI Studio. Nunca se sube |
| `GEMINI_MODEL` | Modelo que se usa | `gemini-3.5-flash-lite` |
| `DATABASE_URL` | Base de datos | Vacío: SQLite en el fichero `solaria.db`. En la URL pública, la de Postgres |

- El `.env` solo se lee al arrancar: si lo cambias, reinicia el servidor.
- Sin clave, la app funciona igual: guarda el contacto, usa la plantilla fija y avisa en la ficha.

### Pasar los tests
```bash
pytest
# Windows, sin activar el entorno: .venv\Scripts\python -m pytest
```
Los tests nunca llaman a Gemini: usan respuestas simuladas.

URL desplegada: *Pendiente*.

## 4. Cómo está hecho
Python, FastAPI, Jinja2 con HTMX, SQLAlchemy y pytest. La casa 3D de la portada usa Three.js desde un CDN: sin internet o sin WebGL no aparece y el resto de la portada sigue igual. Detalle del frontend y el diseño: [docs/frontend.md](docs/frontend.md).

```mermaid
flowchart LR
  F[Formulario] --> S[Servidor FastAPI]
  S --> C[Clasificador]
  S --> P[Puntuación por reglas]
  S --> R[Redactor]
  S --> T[Traspaso]
  S --> D[(Base de datos)]
  P --> Q[Cola de llamadas]
```

**Modelo de datos:** `comerciales`, `contactos`, `interacciones`, `ejecuciones_ia` y `plantillas`.

**Los 3 agentes** son llamadas a Gemini con un rol y un formato de salida fijo:

| Agente | Recibe | Devuelve |
|---|---|---|
| Clasificador | Mensaje del contacto | Tipo de cliente, plazo e intención |
| Redactor | Datos y plantilla | Borrador de respuesta |
| Traspaso | Historial | Resumen de 5 líneas |

**Si Gemini falla:** el contacto se guarda igual, se usa la plantilla fija, se avisa en pantalla y se puede reintentar.

**Puntuación:** son reglas, no IA. Los pesos están comentados en [app/servicios/pesos_puntuacion.py](app/servicios/pesos_puntuacion.py).

**La IA no inventa:** si un borrador o un resumen trae cifras en euros o fechas que no están en los datos, se rechaza. Cada llamada a Gemini se valida con Pydantic y queda registrada en `ejecuciones_ia`, también las que fallan. Diseño en [docs/ia-diseno.md](docs/ia-diseno.md) y [docs/traspaso-diseno.md](docs/traspaso-diseno.md).

**Seguridad básica:** límites de longitud en el formulario (nombre 100, email 120, mensaje 2000), sin `/docs`, cabeceras de seguridad y el texto del cliente siempre escapado.

**Tests y CI:** tests con pytest, en `tests/`. `tests/test_normas.py` vigila las reglas del proyecto: ninguna clave subida, Gemini solo en `app/servicios/ia.py`, el reloj inyectado, emails inventados y la seguridad básica. GitHub Actions los ejecuta en cada Pull Request y en cada cambio de `main` ([.github/workflows/tests.yml](.github/workflows/tests.yml)). Casos de prueba manuales: [qa/casos_de_prueba.md](qa/casos_de_prueba.md).

## 5. El equipo
| Persona | Rol |
|---|---|
| *Paúl Cebrian* | Backend, datos e IA |
| *David Guillera* | Frontend y diseño |
| *Mario Cano* | Producto, calidad y despliegue |

**Decisiones importantes**
- Las prioridades las calculan reglas, para poder explicar cada posición.
- Python con HTMX, para tener un solo proyecto y aprender menos tecnologías a la vez.
- Dos problemas bien resueltos antes que más a medias.

## 6. Lo aprendido
*Pendiente para el jueves.*

- Qué no hace todavía:
  - No envía nada de verdad: el acuse y las respuestas son simulados.
  - No detecta fechas escritas con palabras («esta semana», «el lunes») en la comprobación de que la IA no inventa.
  - Las horas se muestran en UTC (una hora menos que en España en invierno).
  - No hay pantalla para gestionar comerciales.
  - No limita las peticiones por IP ni protege contra CSRF (un ataque que envía formularios en nombre del usuario).
  - Una ficha que no existe devuelve un error 404 en JSON, no una página.
  - En el peor caso, guardar un contacto puede tardar unos 40 segundos si Gemini no responde.
- Qué haríamos distinto:
- Qué nos llevamos:

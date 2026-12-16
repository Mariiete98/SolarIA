# SolarIA
> La herramienta que dice a los comerciales de SolarIA, una empresa de placas solares, a quién llamar primero y les prepara la respuesta.

**Simulación:** empresa y datos inventados. No se envía nada de verdad.

**Estado:** en construcción. Lo marcado como *Pendiente* todavía no está hecho.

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
*Pendiente: capturas y pasos de uso.*

1. **Inicio:** el estado de los tres agentes y la cola de a quién llamar.
2. **Nuevo contacto:** formulario de solicitud.
3. **Ficha:** datos, historial, borrador y actividad de la IA.

## 3. Instalación
*Pendiente de comprobar en un ordenador limpio.*

Requisitos: Python 3.11 o superior y Git.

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

| Variable | Para qué sirve |
|---|---|
| `GEMINI_API_KEY` | Clave de la IA |
| `GEMINI_MODEL` | Modelo que se usa |
| `DATABASE_URL` | Base de datos |

URL desplegada: *Pendiente*.

## 4. Cómo está hecho
Python, FastAPI, Jinja2 con HTMX, SQLAlchemy y pytest. Detalle del frontend y el diseño: [docs/frontend.md](docs/frontend.md).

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

**Tests y CI:** *Pendiente*.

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
- Qué haríamos distinto:
- Qué nos llevamos:

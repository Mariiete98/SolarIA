# Calidad y QA

> Autor: Mario Cano (producto, calidad y despliegue). Todo lo que se prueba son datos inventados: empresa ficticia, emails `@example.com`, sin envíos reales.

## 1. Estrategia

Ningún cambio va directo a `main`. El flujo obligatorio es:

```
Abrir issue → Crear rama → Desarrollar → Abrir PR → Tests automáticos → Revisión → Merge
```

Cada PR describe qué hizo la IA y qué corrigió la persona. Los tests se ejecutan solos en cada PR y en cada cambio de `main`.

## 2. Tests automáticos

Se ejecutan con `pytest` desde la raíz del proyecto. Nunca llaman a Gemini de verdad: las respuestas de la IA están simuladas en los tests.

| Fichero | Qué comprueba |
|---|---|
| `tests/test_normas.py` | Reglas del proyecto: sin claves en el repo, Gemini solo en `ia.py`, sin `datetime.now()` fuera de `reloj.py`, emails `@example.com`, texto del cliente escapado (XSS), `/docs` devuelve 404, cabeceras de seguridad presentes |
| `tests/test_ia.py` | Los 3 agentes con respuestas simuladas: clasificación correcta, rechazo si el JSON llega roto, rechazo si el borrador inventa euros o fechas, registro de fallos en `ejecuciones_ia` |
| `tests/test_interfaz.py` | Las páginas HTML: mini oficina con datos reales, recorrido del contacto, aviso de sin responder, portada siempre de día, officina en pixel art con estado real, 404 en HTML |
| `tests/test_puntuacion.py` | Reglas de puntuación: cada factor suma lo que debe, la temperatura se asigna correcta |
| `tests/test_contactos.py` | Lógica de negocio: cola ordenada, borrador, reasignar, sugerencia de comercial, sin duplicados |

**Reglas que vigila `test_normas.py` concretamente:**

| Regla | Qué comprueba el test |
|---|---|
| Sin claves en el repo | `.env` está en `.gitignore` y no está subido a git |
| `.env.example` sin valores | Ninguna línea de `.env.example` tiene valor después del `=` |
| Sin claves de Google en el código | No aparece `AIza` en ningún fichero del repo |
| Gemini solo en `ia.py` | Ningún otro fichero importa `google.genai` |
| Reloj inyectado | No hay `datetime.now()` fuera de `reloj.py` |
| Emails inventados | Todos los emails del seed y los tests terminan en `@example.com` |
| Sin XSS | El texto de un contacto malicioso aparece escapado en la página |
| Sin `/docs` | `GET /docs` devuelve 404 |
| Cabeceras de seguridad | La respuesta incluye `X-Content-Type-Options`, `X-Frame-Options` y `Referrer-Policy` |

Si `test_normas.py` falla, se arregla el código, nunca el test.

## 3. GitHub Actions CI

Fichero: `.github/workflows/tests.yml`

Se ejecuta automáticamente al:
- Abrir o actualizar un Pull Request.
- Hacer merge a `main`.

Usa Python 3.12 y SQLite en memoria. Las variables de entorno para CI están en el propio fichero del workflow:

```yaml
DATABASE_URL: sqlite:///test.db
GEMINI_API_KEY: test-no-se-usa
GEMINI_MODEL: gemini-test
```

La clave de Gemini es ficticia: los tests la sustituyen con respuestas simuladas, así que no se gasta cuota de API.

## 4. Casos de prueba manuales

Diez casos verificados, en [`qa/casos_de_prueba.md`](../qa/casos_de_prueba.md):

| # | Caso | Estado |
|---|---|---|
| 1 | Registro de un contacto nuevo | ✅ |
| 2 | El Clasificador procesa el contacto | ✅ |
| 3 | La puntuación se calcula correctamente | ✅ |
| 4 | El Redactor genera el borrador | ✅ |
| 5 | La cola de llamadas está ordenada | ✅ |
| 6 | Gemini falla sin romper la app | ✅ (requiere reiniciar el servidor para volver a usar la clave) |
| 7 | No se muestran contactos duplicados | ✅ |
| 8 | Los datos persisten al reiniciar | ✅ |
| 9 | El aviso de simulación siempre está visible | ✅ |
| 10 | La ficha del contacto muestra todo | ✅ |

## 5. Datos de demo

El seed (`python -m seed.cargar`) carga 9 contactos ficticios que cubren todos los estados de la aplicación:

| Contacto | Temperatura | Estado especial |
|---|---|---|
| Marta Sánchez | Caliente | Plazo este mes, pide visita |
| Talleres Ebro S.L. | Caliente | Empresa, plazo 3 meses |
| Jorge Pardo | Templado | Sin comercial asignado |
| Rosa Méndez | Templado | Sin responder (creado hace 3 días) |
| Lucía Campos | Templado | Canal feria |
| Granja Los Olmos | Frío | Sin responder (creado hace 30 h) |
| Andrés Molina | Frío | Canal anuncio |
| Pilar Ortega | Frío | Sin clasificar |
| Sergio Blanco | — | Ya respondido (sale de la cola) |

Todos los emails terminan en `@example.com`. Ningún teléfono real. Nada se envía de verdad.

## 6. Límites conocidos

- **Sin protección CSRF:** un atacante podría enviar formularios en nombre del usuario desde otra web. No implementado por falta de tiempo.
- **Sin límite de peticiones por IP:** no hay protección contra envíos masivos del formulario.
- **Horas en UTC:** la interfaz muestra las fechas en UTC, no en la zona horaria del navegador (una hora menos que en España en invierno).
- **Estado «Activo» aproximado:** significa «terminó una tarea hace menos de 45 s». El backend solo guarda el final de cada ejecución, no el inicio.
- **Sin pruebas de carga:** no se ha probado el comportamiento con muchos usuarios simultáneos.
- **Sin pruebas de accesibilidad automatizadas:** se revisó visualmente con lector de pantalla, pero no hay tests automáticos de accesibilidad.

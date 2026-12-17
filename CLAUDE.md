# CLAUDE.md: SolarIA

## Qué es
Web para una empresa ficticia de placas solares (8 comerciales, 600 contactos al año).
Clasifica los contactos nuevos con IA, prepara la primera respuesta y ordena a quién llamar.
Datos inventados y envíos simulados. No es un chatbot.

## Alcance
1. Nadie con interés se queda sin respuesta (acuse, borrador y alerta).
2. Se llama primero a quien está más cerca de comprar (cola con motivos).
3. Solo si 1 y 2 funcionan: otro comercial puede continuar (historial y resumen de traspaso).

No añadas funciones fuera de esta lista sin preguntar.

## Stack y comandos
Python + FastAPI + Jinja2/HTMX + Tailwind (CDN) + SQLAlchemy + pytest.
SQLite en local y en tests; Postgres en la URL pública (solo cambia `DATABASE_URL`).
Gemini con el SDK `google-genai`; el modelo va en `GEMINI_MODEL`.

- Arrancar: `uvicorn app.main:app --reload`
- Tests: `pytest`
- Datos de prueba: `python -m seed.cargar`

## Estructura
```
app/ main.py, modelos.py, rutas/, plantillas/,
     servicios/{ia.py, clasificador.py, redactor.py, traspaso.py, puntuacion.py, contactos.py}
seed/  tests/  docs/  .github/workflows/tests.yml  .github/pull_request_template.md
```

## Datos
Tablas: `comerciales`, `contactos`, `interacciones`, `ejecuciones_ia`, `plantillas`.
No crees tablas que no se usen.

## Pantallas
- **Inicio:** mini oficina arriba (3 tarjetas) y debajo la cola de a quién llamar, con motivos.
- **Nuevo contacto:** formulario.
- **Ficha:** datos, historial, borrador y actividad de la IA.

La mini oficina muestra por agente avatar, función, estado y última actividad, leídos de
`ejecuciones_ia`. Nunca actividad simulada. Sin animaciones hasta que 1 y 2 funcionen.

## Los 3 agentes (llamadas a Gemini con un rol y salida fija)
- **Clasificador:** texto libre a JSON (tipo de cliente, plazo, intención). Dato que falta: `null`.
- **Redactor:** borrador de la primera respuesta, solo con los datos y plantillas que recibe.
- **Traspaso:** resumen de 5 líneas del historial.

Cada agente en su fichero (`servicios/clasificador.py`, `redactor.py`, `traspaso.py`): su rol, su
esquema Pydantic y su función. Lo común (llamada a Gemini, validación, registro, regla 2) está en
`servicios/ia.py`. Sin frameworks de agentes. El código normal orquesta el flujo.

## Reglas
### Producto
1. Puntuación y alertas son código con reglas explicables. La IA no decide prioridades.
   Los pesos van en un fichero de configuración comentado.
2. La IA no inventa. Un borrador con cifras en euros o fechas que no estén en los datos se rechaza.
3. Toda respuesta de Gemini se valida con Pydantic. Si el JSON viene roto, un reintento.
4. Si Gemini falla, el contacto se guarda igual, se usa la plantilla fija, se avisa en pantalla
   y se puede reintentar. La app nunca se rompe por la IA.
5. Una persona confirma antes de dar una respuesta por enviada o de reasignar un contacto.
6. No se duplican alertas ni tareas.
7. Cada ejecución de la IA queda registrada, también las que fallan.
8. Los datos siguen ahí al reiniciar.
9. Datos siempre inventados (emails `@example.com`, sin teléfonos reales).
   Nada se envía de verdad y la interfaz lo dice.
10. Interfaz en español, con estados de carga, vacío y error. Ningún botón sin función.

### Código
11. Ninguna clave en el código: todo en `.env`, que no se sube. `.env.example` va sin valores.
    Gemini solo se llama desde `app/servicios/ia.py`, en el servidor (los agentes pasan por ahí).
12. El reloj se inyecta (`ahora()`); nunca `datetime.now()` suelto.
13. Los tests no llaman a Gemini: usan respuestas simuladas.
14. Comenta en español lo importante: el equipo está aprendiendo y debe explicar cada fichero.

### Equipo
15. Nada va directo a `main`: issue con una persona responsable, rama, PR y revisión de otra.
16. Cada PR indica qué hizo la IA y qué corregimos. Los tests se ejecutan solos en cada PR.
17. `tests/test_normas.py` comprueba solo las reglas 9, 11 y 12 (claves, .env, Gemini solo en
    ia.py, reloj, emails inventados) y la seguridad básica de la web (texto del cliente escapado,
    sin /docs, cabeceras de seguridad). Si falla, se arregla el código, nunca el test.
18. Los campos del formulario tienen tamaño máximo (nombre 100, email 120, mensaje 2000).

## Cómo debe trabajar Claude
- Antes de modificar: revisa lo que ya existe y di qué ficheros vas a tocar y por qué.
- Trabaja en pasos pequeños y explica cada uno de forma sencilla.
- Antes de un refactor grande, una dependencia nueva o tocar trabajo de otra persona, pregunta.
- Al terminar: qué has hecho, cómo probarlo y qué queda pendiente.
- Ejecuta los tests. No digas que algo funciona si no lo has probado.

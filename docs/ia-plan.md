# IA (Clasificador y Redactor): plan de implementación

> Plan de trabajo de la tarea 3, hecho con ayuda de Claude Code.

**Objetivo:** al guardar un contacto, Gemini lo clasifica (y se vuelve a puntuar) y prepara un borrador; si falla, la app sigue funcionando y se puede reintentar.

**Arquitectura:** `app/servicios/ia.py` contiene una única función que llama al SDK (`_llamar_gemini`), los dos agentes y el registro en `ejecuciones_ia`. `app/servicios/contactos.py` orquesta el flujo: clasificar, puntuar, plantilla y redactar. No hay import circular: `ia.py` no importa `contactos.py`.

**Stack:** FastAPI, SQLAlchemy, Pydantic 2, `google-genai`, pytest.

**Spec:** `docs/ia-diseno.md`

## Restricciones globales
- Gemini solo se llama desde `_llamar_gemini` en `app/servicios/ia.py`. La clave y el modelo salen de `GEMINI_API_KEY` y `GEMINI_MODEL`.
- Tiempo límite: `HttpOptions(timeout=10_000)` (milisegundos).
- Valores permitidos: `tipo_cliente` ∈ {unifamiliar, piso, nave, null}, `plazo` ∈ {este_mes, tres_meses, solo_mirando, null}, `agente` ∈ {clasificador, redactor}.
- Los tests nunca llaman a Gemini. Se usa el reloj `ahora()`. Comentarios en español.
- **Sin commits salvo que Paúl lo pida.** Los pasos de "commit" significan "parar y enseñárselo".

## Puntos de revisión
1. Si `.env` tiene una clave real, los tests que hacen `POST /contactos` llamarían a Gemini. Para evitarlo, un fixture `autouse` en conftest sustituye `_llamar_gemini` por una función que lanza un error (tarea 1).
2. Sin `GEMINI_API_KEY` o sin `GEMINI_MODEL`, el contacto se guarda y el fallo se registra; la app no da error 500 (tarea 3).
3. Si el JSON viene roto dos veces, quedan 2 ejecuciones con `ok=False` y no hay un tercer intento (tarea 1).
4. Un borrador que solo repite la cifra del mensaje ("180 €") se acepta; uno con "5.000 €" inventados se rechaza (tarea 2).
5. Reintentar varias veces no duplica el borrador mostrado: se usa el `borrador_ia` más reciente (tarea 3).

---

### Tarea 1: Clasificador y registro

**Ficheros:** crear `app/servicios/ia.py` y `tests/test_ia.py`; modificar `tests/conftest.py` y `requirements.txt` (añadir `google-genai`).

**Interfaces que produce:**
- `class Clasificacion(BaseModel)`: `tipo_cliente: Literal["unifamiliar","piso","nave"] | None`, `plazo: Literal["este_mes","tres_meses","solo_mirando"] | None`, `factura_mensual: float | None`, `pide_visita: bool | None`, `otro_presupuesto: bool | None`.
- `_llamar_gemini(rol: str, texto: str, esquema: type[BaseModel]) -> str`: devuelve el JSON tal cual llega.
- `_ejecutar(sesion, contacto, agente: str, rol: str, entrada: str, esquema) -> BaseModel | None`: hace 2 intentos como máximo y añade una `EjecucionIA` por intento, con `duracion_ms`. Cualquier excepción cuenta como fallo; solo un `ValidationError` provoca el reintento.
- `clasificar(sesion, contacto) -> bool`: copia los campos al contacto (`None` → `False` en los booleanos) y pone `clasificado_por="ia"`. No hace commit.

- [ ] Instalar: `.venv\Scripts\python -m pip install google-genai` y añadirlo a `requirements.txt`.
- [ ] Fixture `autouse` `sin_gemini(monkeypatch)` en conftest, que hace que `_llamar_gemini` lance `RuntimeError("Gemini desactivado en tests")`.
- [ ] Tests (fallan primero):
  - `test_clasificar_rellena_campos`: el falso devuelve `{"tipo_cliente":"unifamiliar","plazo":"este_mes","factura_mensual":180,"pide_visita":true,"otro_presupuesto":null}` → campos copiados, `clasificado_por=="ia"`, 1 ejecución `ok`.
  - `test_json_roto_reintenta_una_vez`: primera respuesta `"{roto"`, segunda válida → `True` y 2 ejecuciones (la primera con `ok=False`).
  - `test_valor_no_permitido_falla_dos_veces`: siempre `{"tipo_cliente":"chalet",...}` → `False`, 2 ejecuciones con `ok=False` y el contacto sin cambios.
  - `test_error_de_red_se_registra`: el falso lanza un error → `False` y 1 ejecución con `ok=False` y `error` relleno (sin reintento).
- [ ] Implementar. `_llamar_gemini`: `genai.Client(http_options=HttpOptions(timeout=10_000)).models.generate_content(model=os.environ["GEMINI_MODEL"], contents=texto, config=GenerateContentConfig(system_instruction=rol, response_mime_type="application/json", response_schema=esquema)).text`; el JSON se valida con `esquema.model_validate_json`.
- [ ] `pytest` en verde (23 + nuevos). Parar y enseñar.

### Tarea 2: Redactor y regla 2

**Ficheros:** modificar `app/servicios/ia.py` y `tests/test_ia.py`.

**Interfaces que produce:**
- `class Borrador(BaseModel)`: `texto: str`.
- `inventa_datos(texto: str, contacto) -> bool`: devuelve True si hay una cantidad en euros (`\d+([.,]\d+)?\s*(€|euros?)`) o una fecha (`\d{1,2}/\d{1,2}(/\d{2,4})?` o `\d{1,2} de <mes>`) cuyo texto no aparece en `mensaje_original` (en euros también vale si coincide con `f"{factura_mensual:g}"`).
- `redactar(sesion, contacto, plantilla: str) -> bool`: la entrada lleva los datos del contacto y la plantilla. Si el borrador es válido, añade una `Interaccion(tipo="borrador_ia", autor="IA (redactor)")`. Si `inventa_datos` da True, actualiza la última ejecución a `ok=False, error="Borrador rechazado: euros o fechas que no están en los datos"` y devuelve `False`.

- [ ] Tests:
  - `test_redactar_guarda_borrador_ia`
  - `test_borrador_con_euros_inventados_se_rechaza` ("5.000 €")
  - `test_borrador_con_cifra_del_mensaje_se_acepta` (mensaje "pago 180 € al mes", borrador "180 €")
  - `test_borrador_con_fecha_inventada_se_rechaza` ("el 3 de enero")
- [ ] Implementar y `pytest` en verde. Parar y enseñar.

### Tarea 3: Flujo al guardar, borrador, reintento y aviso

**Ficheros:** modificar `app/servicios/contactos.py`, `app/rutas/contactos.py`, `app/plantillas/ficha.html` (aviso y botón mínimos; avisar a David), `tests/test_contactos.py` y `tests/test_ia.py`.

**Consume:** `ia.clasificar` y `ia.redactar`. **Produce:**
- `contactos.plantilla_de(sesion, contacto) -> str`: el cuerpo actual de `borrador()`.
- `contactos.procesar_con_ia(sesion, contacto) -> None`: clasifica, si sale bien llama a `puntuar`, después `redactar(..., plantilla_de(...))` y hace commit. Se llama al final de `crear_contacto`.
- `contactos.borrador(sesion, contacto) -> str`: el texto de la última interacción `borrador_ia` o, si no hay, `plantilla_de`. Se quita el shortcut.
- `ia.ia_fallo(sesion, contacto_id) -> bool`: True si la última ejecución de algún agente tiene `ok=False`.
- Ruta `POST /contactos/{id}/reintentar_ia` → `procesar_con_ia` → 303 a la ficha (404 si no existe). La ficha recibe además `ia_fallo`.

- [ ] Tests:
  - `test_guardar_sin_gemini_guarda_igual_y_avisa`: la ficha tiene 200 y contiene "Reintentar"; el borrador es la plantilla.
  - `test_guardar_con_gemini_puntua_y_usa_borrador_ia`: el falso responde según el esquema; puntuación > 0 y la ficha muestra el borrador de la IA.
  - `test_reintentar_ia_tras_fallo`: primero falla, se reintenta con un falso que funciona, y el aviso desaparece.
  - `test_reintentar_dos_veces_muestra_ultimo_borrador`.
- [ ] Revisar que siguen pasando los tests de contactos que ya existían; `puntuacion == 0` sigue siendo cierto porque Gemini está desactivado.
- [ ] Implementar y `pytest` en verde.
- [ ] Prueba manual: `uvicorn app.main:app --reload` sin clave → crear un contacto → ver el aviso y el botón. Con clave → ver la clasificación y el borrador.
- [ ] Parar y enseñar. Preparar un resumen para el PR: qué hizo la IA y qué corregimos.

# Diseño: IA (Clasificador y Redactor) — tarea 3

## Por qué
Regla 1 del alcance: nadie con interés se queda sin respuesta. La IA rellena los datos que
puntúan (para la cola) y propone un primer borrador. Nunca decide prioridades.

## Decisiones (acordadas con Paúl el 16/12)
- **Al guardar**, de forma síncrona, con tiempo límite (10 s por llamada). Descartado el segundo
  plano: la ficha saldría a medias y habría que recargar.
- **Modelo:** uno "flash", leído de `GEMINI_MODEL` (lo rellena Paúl en su `.env`).
- **Aviso de fallo y botón Reintentar en la ficha:** los añade Paúl (mínimos) y se avisa a David.
- **Mini oficina:** fuera de este PR (PR aparte).

## Cómo
- `app/servicios/ia.py`: única función que llama al SDK `google-genai` (`_llamar_gemini`); los
  tests la sustituyen. `clasificar(sesion, contacto)` y `redactar(sesion, contacto, plantilla)`.
- Clasificador: salida validada con Pydantic (valores solo los acordados, lo que falte `null`).
  JSON roto: 1 reintento. Éxito: `clasificado_por="ia"` y `puntuar()` otra vez.
- Redactor: si el borrador trae cifras en euros o fechas que no estén en los datos, se rechaza
  (regla 2). Aceptado: interacción `borrador_ia`. `contactos.borrador()` lo usa si existe.
- Cada llamada (también fallos) se guarda en `ejecuciones_ia`.
- Si Gemini falla: el contacto ya está guardado, se usa la plantilla fija, la ficha avisa y
  `POST /contactos/{id}/reintentar_ia` vuelve a intentarlo. El fallo se deduce de la última
  ejecución de cada agente (no se añade ninguna columna).

## Fuera de alcance
Traspaso, mini oficina, segundo plano.

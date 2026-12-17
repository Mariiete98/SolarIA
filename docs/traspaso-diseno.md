# Diseño: Traspaso (reasignar con resumen de la IA)

## Por qué
Punto 3 del alcance: otro comercial puede continuar un contacto (historial y resumen de traspaso).
Solo se hace porque 1 y 2 ya funcionan (con Gemini real desde el 16/12).

## Decisiones (Paúl, 17/12)
- **Un solo paso:** en la ficha se elige comercial y se pulsa "Confirmar reasignación". Ese clic
  es la confirmación de una persona (regla 5). Descartado el flujo en dos pasos (ver el resumen
  antes de confirmar): más pantallas y más trabajo en plantillas el día de la entrega.
- **Si Gemini falla:** se reasigna igual, el resumen lo hace el código (últimas 5 entradas del
  historial), la ficha avisa y "Reintentar IA" regenera el resumen (regla 4).

## Cómo
- `ia.py`: agente Traspaso. Salida validada con Pydantic: de 1 a 5 líneas. Se rechaza si trae
  euros o fechas que no estén en el historial (regla 2). Traspaso pasa a "conectado" en la mini oficina.
- `contactos.py`: `reasignar(...)`. Si ya es su comercial, no hace nada (regla 6). Guarda una
  interacción `traspaso` con "De X a Y" y el resumen.
- "Reintentar IA" repite solo los agentes cuyo último intento falló (si se vuelve a clasificar,
  también se vuelve a redactar, porque cambia la plantilla). El resumen regenerado sustituye al
  del último traspaso, sin crear otro.
- Ruta acordada `POST /contactos/{id}/reasignar` (campo `comercial_id`). La ficha recibe `comerciales`.
- Ficha: desplegable de comerciales activos (sin el actual) y botón, mínimos; avisar a David.

## Fuera de alcance
Usuarios y permisos (quién reasigna: "Equipo SolarIA"), ver el resumen antes de confirmar.

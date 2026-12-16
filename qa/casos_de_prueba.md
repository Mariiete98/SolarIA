# Casos de prueba — SolarIA QA

Documento para verificar manualmente los flujos principales cuando los agentes estén listos.
Los contactos usados son los de `qa/data/contactos_demo.json`.

---

## 1. Registro de un contacto nuevo

**Pasos:**
1. Ir a `/contactos/nuevo`
2. Rellenar el formulario con los datos de María López (`maria@example.com`)
3. Enviar

**Resultado esperado:**
- El contacto aparece en la cola de inicio
- El estado es `nuevo`
- No hay errores en pantalla

---

## 2. El Clasificador procesa el contacto

**Contacto:** María López — "Quiero instalar placas solares este mes"

**Resultado esperado:**
- `tipo_cliente` = Particular
- `plazo` = este_mes
- `pide_visita` = false
- El campo `clasificado_por` cambia de `manual` a `clasificador`
- La ejecución queda registrada en `ejecuciones_ia`

---

## 3. La puntuación se calcula correctamente

**Verificar por contacto:**

| Contacto | Prioridad esperada | Temperatura esperada |
|---|---|---|
| María López | Alta | caliente |
| Taller Norte | Media | templado |
| Javier Martín | Alta | caliente |
| Familia García | Baja | frío |
| Restaurante Sol | Media | templado |

**Regla importante:** la puntuación la calculan las reglas de código, no Gemini.

---

## 4. El Redactor genera el borrador

**Contacto:** María López

**Resultado esperado:**
- Se muestra un borrador de primera respuesta en la ficha del contacto
- El borrador no contiene cifras en euros ni fechas que no estén en los datos del formulario
- Si no hay plantilla para ese tipo de cliente, usa la plantilla genérica

---

## 5. La cola de llamadas está ordenada

**Resultado esperado:**
- La cola de inicio muestra los contactos de mayor a menor puntuación
- María López y Javier Martín (Alta) aparecen antes que Taller Norte y Restaurante Sol (Media)
- Familia García (Baja) aparece al final

---

## 6. Gemini falla — la app no se rompe

**Pasos:**
1. Poner una `GEMINI_API_KEY` incorrecta en el `.env`
2. Registrar un contacto nuevo

**Resultado esperado:**
- El contacto se guarda igualmente en la base de datos
- Se muestra un aviso en pantalla: el análisis no se ha podido completar
- Aparece un botón para reintentar
- La cola sigue mostrando los contactos ya guardados
- La ejecución fallida queda registrada en `ejecuciones_ia` con `ok = false`

---

## 7. No se duplican alertas ni tareas

**Pasos:**
1. Registrar a Javier Martín (contacto sin respuesta)
2. Lanzar el agente de seguimiento dos veces

**Resultado esperado:**
- Solo existe una tarea o alerta para Javier Martín
- La segunda ejecución detecta que ya existe y no crea otra

---

## 8. Los datos persisten al reiniciar

**Pasos:**
1. Registrar los 5 contactos del JSON de demo
2. Parar el servidor (`Ctrl+C`)
3. Volver a arrancar (`uvicorn app.main:app --reload`)
4. Entrar a la cola de inicio

**Resultado esperado:**
- Los 5 contactos siguen ahí
- Las puntuaciones, estados e interacciones no han cambiado

---

## 9. El aviso de simulación siempre está visible

**Resultado esperado:**
- En todas las pantallas se ve el banner: *"SIMULACIÓN · Empresa y datos inventados. No se envía nada de verdad."*
- Ningún botón de "enviar respuesta" lo hace de verdad sin confirmación humana

---

## 10. La ficha del contacto muestra todo

**Contacto:** cualquiera ya procesado

**Resultado esperado:**
- Datos básicos (nombre, email, tipo de cliente, plazo)
- Borrador de primera respuesta
- Puntuación y motivos
- Historial de interacciones
- Registro de ejecuciones de la IA (incluyendo las fallidas)

---

## Estado de los casos

| # | Caso | Estado |
|---|---|---|
| 1 | Registro de contacto nuevo | Pendiente |
| 2 | Clasificador procesa el contacto | Pendiente |
| 3 | Puntuación correcta por contacto | Pendiente |
| 4 | Redactor genera borrador | Pendiente |
| 5 | Cola ordenada por puntuación | Pendiente |
| 6 | Gemini falla sin romper la app | Pendiente |
| 7 | Sin tareas duplicadas | Pendiente |
| 8 | Persistencia al reiniciar | Pendiente |
| 9 | Aviso de simulación visible | Pendiente |
| 10 | Ficha del contacto completa | Pendiente |

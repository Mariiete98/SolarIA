# Casos de prueba — SolarIA QA

Documento para verificar manualmente los flujos principales cuando los agentes estén listos.
Los contactos usados son los de `qa/data/contactos_demo.json`.
Las puntuaciones se calculan con `puntuar()` del módulo `app/servicios/puntuacion.py`.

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

**Contacto:** María López — mensaje: *"Quiero instalar placas en mi casa este mes. Pago unos 180 € de luz, ¿podéis venir a verla?"*

**Resultado esperado:**

| Campo | Valor esperado |
|---|---|
| `tipo_cliente` | `unifamiliar` |
| `plazo` | `este_mes` |
| `pide_visita` | `true` |
| `factura_mensual` | `180` |
| `clasificado_por` | `ia` |

- El agente en `ejecuciones_ia` aparece con `agente = "clasificador"` y `ok = true`
- Ningún campo contiene datos inventados que no estén en el mensaje original

---

## 3. La puntuación se calcula correctamente

Puntuaciones calculadas con las reglas de `puntuar()`. No las decide la IA.

| Contacto | Puntuación | Temperatura | Motivos |
|---|---|---|---|
| María López | 75 | caliente | plazo este mes +35, unifamiliar +15, pide visita +15, factura 180 € +10 |
| Taller Norte | 40 | templado | plazo 3 meses +20, nave +20 |
| Javier Martín | 5 | frio | piso +5 |
| Familia García | 25 | frio | unifamiliar +15, competencia +10 |
| Restaurante Sol | 0 | frio | (ninguno: sin tipo ni plazo conocidos) |

---

## 4. El Redactor genera el borrador

**Contacto:** María López

**Resultado esperado:**
- Se muestra un borrador de primera respuesta en la ficha del contacto
- El borrador no contiene cifras en euros ni fechas que no estén en el mensaje original
- Si no hay plantilla para `unifamiliar`, usa la plantilla genérica (`tipo_cliente = null`)

---

## 5. La cola de llamadas está ordenada

**Resultado esperado:**
- La cola muestra solo los contactos con `estado = nuevo` (Familia García no aparece porque está `respondido`)
- Orden de mayor a menor puntuación: María López (75) → Taller Norte (40) → Javier Martín (5) → Restaurante Sol (0)

---

## 6. Gemini falla — la app no se rompe

**Pasos:**
1. Poner una `GEMINI_API_KEY` incorrecta en el `.env`
2. Registrar un contacto nuevo

**Resultado esperado:**
- El contacto se guarda igualmente en la base de datos
- Se muestra un aviso en pantalla: el análisis no se ha podido completar
- Aparece opción para reintentar
- La cola sigue mostrando los contactos ya guardados
- La ejecución fallida queda en `ejecuciones_ia` con `ok = false` y el mensaje de error

---

## 7. No se muestran contactos duplicados

**Contacto:** Javier Martín — lleva más de 24 horas sin respuesta (`creado_en` antiguo)

**Pasos:**
1. Cargar a Javier con `creado_en` de hace más de 24 horas
2. Abrir la página de inicio
3. Recargarla varias veces

**Resultado esperado:**
- Javier aparece una sola vez en la cola con el aviso de "sin responder"
- No se crean interacciones ni alertas duplicadas en cada recarga
- El aviso lo activa la fecha (`creado_en`), no el texto del mensaje

---

## 8. Los datos persisten al reiniciar

**Pasos:**
1. Cargar los contactos oficiales con `python -m seed.cargar` (los 9 de `seed/cargar.py`: Marta, Talleres Ebro, Jorge, Rosa, Lucía Campos, Granja Los Olmos, Andrés, Pilar y Sergio), o meter los 5 contactos del JSON a mano desde `/contactos/nuevo`
2. Parar el servidor (`Ctrl+C`)
3. Volver a arrancar (`uvicorn app.main:app --reload`)
4. Entrar a la cola de inicio

**Nota:** `python -m seed.cargar` carga los datos de `seed/cargar.py`, no el JSON de `qa/data/`. El JSON es solo referencia para QA.

**Resultado esperado:**
- Los contactos siguen ahí con sus puntuaciones y estados
- Las interacciones no han desaparecido

---

## 9. El aviso de simulación siempre está visible

**Resultado esperado:**
- En todas las pantallas se ve: *"SIMULACIÓN · Empresa y datos inventados. No se envía nada de verdad."*
- Ningún botón de "enviar respuesta" lo hace sin confirmación humana

---

## 10. La ficha del contacto muestra todo

**Contacto:** cualquiera ya procesado

**Resultado esperado:**
- Datos básicos (nombre, email, tipo de cliente, plazo)
- Borrador de primera respuesta del Redactor
- Puntuación, temperatura y motivos
- Historial de interacciones
- Registro de ejecuciones de la IA (incluyendo las fallidas)

---

## Estado de los casos

| # | Caso | Estado |
|---|---|---|
| 1 | Registro de contacto nuevo | Correcto ✅ |
| 2 | Clasificador procesa el contacto | Correcto ✅ |
| 3 | Puntuación correcta por contacto | Correcto ✅ |
| 4 | Redactor genera borrador | Correcto ✅ |
| 5 | Cola ordenada y filtrada por estado | Correcto ✅ |
| 6 | Gemini falla sin romper la app | Correcto ✅ Se registra pero se debe reiniciar el servidor para funcionar Gemini otra vez  | 
| 7 | Sin contactos duplicados en cola | Correcto ✅ |
| 8 | Persistencia al reiniciar | Correcto ✅ |
| 9 | Aviso de simulación visible | Correcto ✅ |
| 10 | Ficha del contacto completa | Correcto ✅ |

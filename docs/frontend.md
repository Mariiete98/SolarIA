# Frontend y diseño

> **Borrador.** Lo marcado como *Pendiente* se completará cuando el producto esté terminado.
> Autor: David Guillera (frontend y diseño). Todo lo que se ve es simulación: empresa y datos inventados.

## 1. Qué es el frontend de SolarIA
Es todo lo que ve la persona usuaria: tres pantallas hechas con **plantillas HTML** que el servidor (FastAPI) rellena con datos.
No hay un proyecto aparte ni pasos de compilación: se edita un `.html`, se recarga el navegador y se ve el cambio.

| Pieza | Para qué |
|---|---|
| **Jinja2** | Plantillas: mezclan HTML con datos (`{{ c.nombre }}`, bucles, condiciones) |
| **Tailwind (CDN)** | Estilos escribiendo clases en el HTML. La marca se define en `base.html` |
| **SVG** | Ilustraciones y gráficos dibujados en código: sin imágenes que descargar |
| **JavaScript mínimo** | Solo efectos visuales (cielo, contadores, scroll). Nunca decide nada del negocio |

## 2. Las pantallas
| Pantalla | Ruta | Qué muestra |
|---|---|---|
| **Inicio** | `/` | Portada, mini oficina con los 3 agentes y la cola de a quién llamar, con sus motivos |
| **Nuevo contacto** | `/contactos/nuevo` | Formulario con errores por campo |
| **Ficha** | `/contactos/{id}` | Datos, puntuación, borrador de respuesta, historial y actividad de la IA |

*Pendiente: capturas de cada pantalla.*

## 3. Cómo están organizadas las plantillas
Están en `app/plantillas/`. Las que empiezan por `_` son piezas pequeñas que se reutilizan.

| Fichero | Qué es |
|---|---|
| `base.html` | Esqueleto común: cabecera, aviso de simulación, pie, estilos de animación y los pocos scripts. Todas las páginas lo heredan |
| `inicio.html`, `nuevo_contacto.html`, `ficha.html` | Las tres pantallas |
| `_escena.html` | La escena de la portada: cielo, sol, nubes, colinas y paneles que se inclinan hacia el sol |
| `_oficina.html` | La oficina virtual en pixel art de los agentes de IA (SVG + script que lee los datos reales) |
| `_casa3d.html` | La casa 3D de la portada (Three.js por CDN; solo en pantallas anchas) |
| `_anillo.html` | El anillo de puntuación de cada contacto |
| `_ilustracion.html` | Ilustración pequeña del sol y los paneles (formulario y cola vacía) |

## 4. Decisiones de diseño y por qué
- **Marca:** ámbar "sol" para las acciones y azul noche para la portada. Se cambia en un solo sitio (`tailwind.config` de `base.html`).
- **Temperatura con color:** caliente = rojo, templado = ámbar, frío = azul. Se ve a quién llamar sin leer. El color nunca va solo: siempre acompaña a una palabra.
- **Anillo de puntuación:** el círculo se llena según los puntos. Los motivos que explican la puntuación van debajo, como pide la regla 1 (reglas explicables).
- **Portada con cielo vivo:** siempre de día. Al bajar con el scroll el sol avanza hasta el atardecer; la casa 3D y los paneles lo siguen. Los paneles dorados son la proporción real de contactos calientes.
- **Mini oficina («Tu equipo de IA»):** una sola oficina cenital en pixel art con 3 salas (Recepción = Clasificador, Despacho = Redactor, Coordinación = Traspaso). Cada sala se ilumina según el estado **real** de su agente (activo si terminó una tarea hace < 45 s, correcto, error o sin actividad) y las conexiones entre salas solo se animan si dos agentes trabajaron casi a la vez. En Inicio solo hay una franja compacta (agentes, aviso si alguno falló, miniatura y el botón «Entrar en la oficina»); la oficina completa se abre en una ventana a pantalla completa. Al pulsar una sala se ve su detalle. Se refresca sola cada 8 s. El backend aún no guarda el inicio de una tarea, así que «trabajando ahora mismo» exacto no se puede saber.
- **Todo en español**, con estados de **vacío**, **error** y **carga** (el botón se bloquea y cambia de texto al enviar).

## 5. Reglas del CLAUDE.md y cómo se cumplen
| Regla | En el frontend |
|---|---|
| 9. Datos inventados y envíos simulados | Barra "SIMULACIÓN" fija en todas las páginas; el formulario pide emails `@example.com` |
| 10. Español, vacío/error/carga, ningún botón sin función | Cada botón tiene una ruta detrás; "Reintentar IA" solo aparece si hay un fallo real |
| Mini oficina | Lee de `ejecuciones_ia`. **Nunca hay actividad simulada** |
| Sin animaciones hasta que 1 y 2 funcionen | **Excepción autorizada** por el responsable de frontend (ver PR #18). Ninguna animación finge trabajo de la IA, y todas se apagan con "reducir movimiento" del sistema |

## 6. Qué datos espera cada plantilla (acuerdo con backend)
Si el backend cambia estos datos, hay que avisar a frontend (y viceversa).

**Inicio (`inicio.html`)**
- `cola`: lista de contactos con `id`, `nombre`, `tipo_cliente`, `puntuacion`, `temperatura`, `motivos`, `comercial` (texto o vacío) y `sin_responder`.
- `horas_aviso`: horas tras las que sale el aviso de "sin responder".
- `agentes`: lista con `nombre`, `funcion`, `estado` (`ok`, `error` o `sin`) y `ultima` (fecha o vacío). El servidor la lee de `ejecuciones_ia` (`ia.agentes()`), así que la mini oficina muestra el estado real. Si la lista no llega, la plantilla pinta los tres agentes como "Sin datos" (plan B, sin actividad inventada).

**Nuevo contacto:** `datos` (lo ya escrito) y `errores` (lista de textos).

**Ficha:** `c` (el contacto), `sin_responder`, `horas_aviso`, `borrador`, `actividad_ia` e `ia_fallo`.

## 7. Cómo probarlo
```
pip install -r requirements.txt
python -m seed.cargar
uvicorn app.main:app --reload
```
Abrir http://127.0.0.1:8000 (con **Ctrl + F5** la primera vez, para ver la entrada animada).
Para ver la noche, cambia la hora del ordenador a las 21:00.

## 8. Pendiente
- Capturas de las tres pantallas.
- Probar la mini oficina con ejecuciones reales de Gemini (verde si fue bien, rojo si falló) y añadir su captura.
- Revisar la portada en móvil: la escena se recorta por los lados y el sol puede quedar fuera según la hora.
- Pruebas de accesibilidad con lector de pantalla.

## 9. Notas para "Lo aprendido" *(borrador)*
- **Lo que costó:** el sol y las nubes de la portada desaparecían en pantallas anchas, porque el dibujo se recortaba por arriba. Se arregló colocándolos con porcentajes en vez de dentro del SVG. Moraleja: probar a varios tamaños de pantalla, no solo en el nuestro.
- **Un error por no comprobar:** escribir `{% include %}` dentro de un comentario HTML rompió 14 tests, porque Jinja lo ejecuta aunque sea un comentario. Los tests lo detectaron al momento.
- **Un acople invisible:** un test buscaba la puntuación por su clase de CSS, así que un cambio de diseño lo rompía. Mejor buscar por un atributo propio, como `data-puntuacion`.
- **Coordinación:** hicimos a la vez dos versiones de lo mismo (guardar contactos y cola desde la base de datos). Lo detectamos a tiempo mirando los PR abiertos antes de subir. Conviene mirar siempre qué hay abierto antes de empezar una tarea.
- **Trabajar con IA:** pide cosas pequeñas y comprueba cada una abriendo la web; la IA no ve tu pantalla y a veces lo que "funciona" en el código no se ve bien.

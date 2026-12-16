# Este fichero hace que la carpeta app sea un paquete de Python.
# Python lo ejecuta antes que cualquier otro fichero de app/, así que aquí cargamos el .env.

from dotenv import load_dotenv

# Lee las claves del .env (DATABASE_URL, GEMINI_API_KEY...) y las pone como variables de entorno.
# Si no hay .env (en GitHub Actions, por ejemplo) no pasa nada.
# No pisa las variables que ya existan: en el servidor mandan las de su configuración.
load_dotenv()

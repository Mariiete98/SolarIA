"""El reloj de la aplicación.

Todo el código pide la hora aquí, así en los tests y en la demo podemos cambiarla.
"""

from datetime import datetime, timezone


def ahora() -> datetime:
    # Hora universal (UTC), sin zona, para guardarla igual en SQLite y Postgres
    return datetime.now(timezone.utc).replace(tzinfo=None)

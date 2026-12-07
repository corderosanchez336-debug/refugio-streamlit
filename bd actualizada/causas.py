import psycopg2
from psycopg2 import extras


def _existe_relacion(conexion, nombre_relacion):
    """Verifica si existe una tabla o vista en el esquema public de PostgreSQL."""
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'public'
              AND table_name = %s
            LIMIT 1
            """,
            (nombre_relacion,),
        )
        return cursor.fetchone() is not None


def _obtener_columnas_public(conexion, nombre_tabla):
    """Devuelve nombres de columnas de una tabla en el esquema public."""
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = %s
            ORDER BY ordinal_position
            """,
            (nombre_tabla,),
        )
        return [fila[0] for fila in cursor.fetchall()]


def obtener_causas_disponibles(conexion):
    """Devuelve lista de tuplas (causa_id, 'id - nombre') para selectboxes."""
    if not _existe_relacion(conexion, "causas"):
        return []

    cols = _obtener_columnas_public(conexion, "causas")
    if not cols:
        return []

    col_id = next(
        (c for c in cols if c.lower() in ("causa_id", "id_causa", "id")),
        cols[0],
    )
    col_nombre = next(
        (
            c
            for c in cols
            if c.lower() in ("nombre", "titulo", "nombre_causa", "causa")
        ),
        cols[1] if len(cols) > 1 else cols[0],
    )

    with conexion.cursor() as cursor:
        cursor.execute(
            f'SELECT "{col_id}", "{col_nombre}" FROM causas ORDER BY "{col_id}"'
        )
        return [(fila[0], f"{fila[0]} - {fila[1]}") for fila in cursor.fetchall()]


def obtener_avance_causas(conexion):
    """Consulta vista_avance_causas si existe; si no, consulta la tabla causas."""
    with conexion.cursor() as cursor:
        if _existe_relacion(conexion, "vista_avance_causas"):
            cursor.execute("SELECT * FROM vista_avance_causas")
            columnas = [desc[0] for desc in cursor.description]
            return columnas, cursor.fetchall()

        if _existe_relacion(conexion, "causas"):
            cursor.execute("SELECT * FROM causas")
            columnas = [desc[0] for desc in cursor.description]
            return columnas, cursor.fetchall()

        return [], []


def registrar_causa(conexion, nombre, meta_financiera, monto_acumulado=0.0):
    """Registra una nueva causa en la tabla causas y devuelve su causa_id."""
    if not str(nombre or "").strip():
        raise ValueError("El nombre de la causa es obligatorio.")

    nombre_limpio = str(nombre).strip()
    meta_val = float(meta_financiera or 0.0)
    acumulado_val = float(monto_acumulado or 0.0)

    with conexion.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO causas (
                nombre,
                descripcion,
                meta_financiera,
                monto_acumulado,
                fecha_inicio,
                fecha_cierre
            )
            VALUES (%s, %s, %s, %s, CURRENT_DATE, NULL)
            RETURNING causa_id
            """,
            (nombre_limpio, None, meta_val, acumulado_val),
        )
        fila = cursor.fetchone()
        conexion.commit()
        return fila[0] if fila else None
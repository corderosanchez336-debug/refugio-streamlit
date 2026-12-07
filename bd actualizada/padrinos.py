import psycopg2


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


def obtener_donantes_para_padrino(conexion):
    """Devuelve lista de tuplas (donante_id, etiqueta) desde donantes."""
    if not _existe_relacion(conexion, "donantes"):
        return []

    cols = _obtener_columnas_public(conexion, "donantes")
    if not cols:
        return []

    col_id = next(
        (c for c in cols if c.lower() in ("donante_id", "id_donante", "id")),
        cols[0],
    )
    col_nombre = next(
        (c for c in cols if "nombre" in c.lower()),
        cols[1] if len(cols) > 1 else cols[0],
    )

    with conexion.cursor() as cursor:
        cursor.execute(
            f'SELECT "{col_id}", "{col_nombre}" FROM donantes ORDER BY "{col_id}"'
        )
        return [(fila[0], f"{fila[0]} - {fila[1]}") for fila in cursor.fetchall()]


def obtener_mascotas_para_padrino(conexion):
    """Devuelve lista de tuplas (mascota_id, etiqueta) desde mascotas."""
    if not _existe_relacion(conexion, "mascotas"):
        return []

    cols = _obtener_columnas_public(conexion, "mascotas")
    if not cols:
        return []

    col_id = next(
        (c for c in cols if c.lower() in ("mascota_id", "id_mascota", "id")),
        cols[0],
    )
    col_nombre = next(
        (c for c in cols if "nombre" in c.lower()),
        cols[1] if len(cols) > 1 else cols[0],
    )

    with conexion.cursor() as cursor:
        cursor.execute(
            f'SELECT "{col_id}", "{col_nombre}" FROM mascotas ORDER BY "{col_id}"'
        )
        return [(fila[0], f"{fila[0]} - {fila[1]}") for fila in cursor.fetchall()]


def obtener_padrinos_activos(conexion):
    """Consulta vista_padrinos_activos si existe; si no, consulta padrinos."""
    with conexion.cursor() as cursor:
        if _existe_relacion(conexion, "vista_padrinos_activos"):
            cursor.execute("SELECT * FROM vista_padrinos_activos")
            columnas = [desc[0] for desc in cursor.description]
            return columnas, cursor.fetchall()

        if _existe_relacion(conexion, "padrinos"):
            cursor.execute("SELECT * FROM padrinos")
            columnas = [desc[0] for desc in cursor.description]
            return columnas, cursor.fetchall()

        return [], []


def registrar_padrino(
    conexion, donante_id, mascota_id=None, monto_mensual=0.0, estatus="ACTIVO"
):
    """Registra un padrino vinculando donante_id y mascota_id y devuelve padrino_id."""
    if donante_id is None:
        raise ValueError("Debes seleccionar un donante.")
    if mascota_id is None:
        raise ValueError("Debes seleccionar una mascota para apadrinar.")

    monto_val = float(monto_mensual or 0.0)
    estatus_limpio = str(estatus or "ACTIVO").strip().upper()
    if estatus_limpio not in ("ACTIVO", "INACTIVO"):
        estatus_limpio = "ACTIVO"

    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                """
                INSERT INTO padrinos (
                    donante_id,
                    mascota_id,
                    monto_mensual,
                    fecha_inicio,
                    estatus
                )
                VALUES (%s, %s, %s, CURRENT_DATE, %s)
                RETURNING padrino_id
                """,
                (int(donante_id), int(mascota_id), monto_val, estatus_limpio),
            )
            fila = cursor.fetchone()
            conexion.commit()
            return fila[0] if fila else None
        except Exception:
            conexion.rollback()
            raise
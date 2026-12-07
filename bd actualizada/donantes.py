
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


def _calcular_respaldo_donaciones(conexion):
    with conexion.cursor() as cursor:
        if not _existe_relacion(conexion, "donaciones"):
            cursor.execute(
                """
                SELECT donante_id, nombre, 0::NUMERIC AS total_donado
                FROM donantes
                ORDER BY donante_id
                """
            )
            return cursor.fetchall()

        cursor.execute(
            """
            SELECT d.donante_id,
                   d.nombre,
                   COALESCE(SUM(dn.monto), 0) AS total_donado
            FROM donantes d
            LEFT JOIN donaciones dn ON dn.donante_id = d.donante_id
            GROUP BY d.donante_id, d.nombre
            ORDER BY d.donante_id
            """
        )
        return cursor.fetchall()


def obtener_totales_donantes(conexion):
    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                """
                SELECT donante_id,
                       nombre,
                       total_donado_por_donante(donante_id) AS total_donado
                FROM donantes
                ORDER BY donante_id
                """
            )
            return cursor.fetchall()
        except psycopg2.Error:
            conexion.rollback()
            return _calcular_respaldo_donaciones(conexion)


def obtener_columnas_donante(conexion):
    """Devuelve las columnas editables de la tabla donantes (excluyendo PK y timestamps)."""
    cols = _obtener_columnas_public(conexion, "donantes")
    columnas = []
    for campo in cols:
        if campo.lower() in ("donante_id", "created_at", "updated_at", "fecha_registro"):
            continue
        columnas.append(
            {
                "nombre": campo,
                "tipo": "text",
                "obligatorio": campo.lower() in ("nombre", "email"),
                "default": None,
            }
        )
    return columnas


def obtener_registro_donaciones(conexion):
    """Devuelve el historial de donaciones con donante, causa, monto y método de pago."""
    if not _existe_relacion(conexion, "donaciones"):
        return [], []

    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT dn.donacion_id AS "ID Donación",
                   COALESCE(d.nombre, 'Sin donante') AS "Donante",
                   COALESCE(c.nombre, 'Sin causa específica (general)') AS "Causa",
                   dn.monto AS "Monto",
                   dn.metodo_pago AS "Método de pago",
                   dn.fecha AS "Fecha"
            FROM donaciones dn
            LEFT JOIN donantes d ON dn.donante_id = d.donante_id
            LEFT JOIN causas c ON dn.causa_id = c.causa_id
            ORDER BY dn.donacion_id DESC
            """
        )
        columnas = [desc[0] for desc in cursor.description]
        return columnas, cursor.fetchall()


def guardar_donante_completo(
    conexion,
    datos_donante,
    monto_donacion=0.0,
    metodo_pago="EFECTIVO",
    causa_id=None,
):
    if not datos_donante:
        raise ValueError("No hay datos del donante para guardar.")

    for campo, valor in datos_donante.items():
        if "nombre" in campo.lower() and not str(valor or "").strip():
            raise ValueError(f"El campo '{campo}' es obligatorio.")

    cols_permitidas = set(_obtener_columnas_public(conexion, "donantes")) - {
        "donante_id",
        "created_at",
        "updated_at",
        "fecha_registro",
    }

    columnas_sql = []
    valores_sql = []

    for campo, valor in datos_donante.items():
        if campo not in cols_permitidas:
            continue
        if valor is None or (isinstance(valor, str) and valor.strip() == ""):
            continue
        columnas_sql.append(f'"{campo}"')
        valores_sql.append(valor.strip() if isinstance(valor, str) else valor)

    if not columnas_sql:
        raise ValueError("Completa al menos un campo del donante.")

    placeholders = ", ".join(["%s"] * len(valores_sql))
    cols_texto = ", ".join(columnas_sql)

    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                f"""
                INSERT INTO donantes ({cols_texto})
                VALUES ({placeholders})
                RETURNING donante_id
                """,
                tuple(valores_sql),
            )
            fila_donante = cursor.fetchone()
            if not fila_donante:
                raise RuntimeError("No se pudo obtener el ID del donante registrado.")
            donante_id = fila_donante[0]

            monto = float(monto_donacion or 0.0)
            if monto > 0 and _existe_relacion(conexion, "donaciones"):
                metodo_limpio = (
                    str(metodo_pago or "EFECTIVO")
                    .strip()
                    .upper()
                    .replace(" ", "_")
                )
                if metodo_limpio not in ("TRANSFERENCIA", "TARJETA", "EFECTIVO", "PAYPAL"):
                    metodo_limpio = "EFECTIVO"

                causa_val = int(causa_id) if causa_id is not None else None

                cursor.execute(
                    """
                    INSERT INTO donaciones (
                        donante_id,
                        causa_id,
                        padrino_id,
                        monto,
                        fecha,
                        metodo_pago
                    )
                    VALUES (%s, %s, NULL, %s, CURRENT_TIMESTAMP, %s)
                    """,
                    (donante_id, causa_val, monto, metodo_limpio),
                )

            conexion.commit()
            return donante_id
        except Exception:
            conexion.rollback()
            raise
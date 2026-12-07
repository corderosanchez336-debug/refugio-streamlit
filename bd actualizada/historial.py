import psycopg2


def registrar_atencion(conexion, datos):
    """Registra una atención en historial_medico y confirma la transacción."""
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO historial_medico
                (mascota_id, atencion_medica, vacuna_aplicada,
                 fecha_aplicacion, proxima_cita, observaciones)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            datos,
        )
    conexion.commit()


def consultar_historial(conexion, mascota_id):
    """Consulta el historial médico mediante la función en PostgreSQL con respaldo directo."""
    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                "SELECT * FROM consultar_historial_medico(%s)",
                (mascota_id,),
            )
            columnas = [columna[0] for columna in cursor.description]
            filas = cursor.fetchall()
            return columnas, filas
        except psycopg2.Error:
            conexion.rollback()
            cursor.execute(
                """
                SELECT h.*, m.nombre AS mascota
                FROM historial_medico h
                JOIN mascotas m ON h.mascota_id = m.mascota_id
                WHERE h.mascota_id = %s
                ORDER BY h.fecha_aplicacion DESC, h.historial_id DESC
                """,
                (mascota_id,),
            )
            columnas = [columna[0] for columna in cursor.description]
            filas = cursor.fetchall()
            return columnas, filas
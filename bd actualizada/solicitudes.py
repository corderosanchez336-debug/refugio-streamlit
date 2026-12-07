import psycopg2


def obtener_ids_adoptantes(conexion):
    with conexion.cursor() as cursor:
        cursor.execute("SELECT adoptante_id FROM adoptantes ORDER BY adoptante_id")
        return [fila[0] for fila in cursor.fetchall()]


def registrar_solicitud(conexion, adoptante_id, mascota_id):
    """Registra una solicitud de adopción y pone la mascota en EN_PROCESO."""
    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                """
                INSERT INTO solicitudes_adopcion (adoptante_id, mascota_id)
                VALUES (%s, %s)
                RETURNING solicitud_id
                """,
                (adoptante_id, mascota_id),
            )
            cursor.execute(
                """
                UPDATE mascotas
                SET estado_adopcion = 'EN_PROCESO'
                WHERE mascota_id = %s
                """,
                (mascota_id,),
            )
            conexion.commit()
            return "Solicitud registrada correctamente."
        except psycopg2.Error:
            conexion.rollback()
            raise


def obtener_solicitudes(conexion):
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT solicitud_id, adoptante_id, mascota_id,
                   fecha_solicitud, estado_tramite
            FROM solicitudes_adopcion
            ORDER BY solicitud_id
            """
        )
        return cursor.fetchall()


def actualizar_estado_solicitud(conexion, solicitud_id, nuevo_estado):
    # El UPDATE activa el trigger trg_sincronizar_estado_adopcion, que
    # sincroniza el estado_adopcion de la mascota en PostgreSQL
    estado_limpio = str(nuevo_estado).strip().upper().replace(" ", "_")
    with conexion.cursor() as cursor:
        try:
            cursor.execute(
                """
                UPDATE solicitudes_adopcion
                SET estado_tramite = %s
                WHERE solicitud_id = %s
                """,
                (estado_limpio, solicitud_id),
            )
            filas = cursor.rowcount
            conexion.commit()
            return filas
        except psycopg2.Error:
            conexion.rollback()
            raise
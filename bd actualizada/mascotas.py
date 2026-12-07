import psycopg2


def obtener_mascotas(conexion):
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT mascota_id, nombre, especie, raza, anio_nacimiento,
                   estado_salud, estado_adopcion,
                   verificar_disponibilidad_mascota(mascota_id) AS disponibilidad,
                   created_at
            FROM mascotas
            ORDER BY mascota_id
            """
        )
        return cursor.fetchall()


def obtener_mascotas_para_editar(conexion):
    # Índices: 0=mascota_id, 1=nombre, 2=especie, 3=raza,
    #          4=anio_nacimiento, 5=estado_salud, 6=estado_adopcion, 7=foto
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            SELECT mascota_id, nombre, especie, raza, anio_nacimiento,
                   estado_salud, estado_adopcion, foto
            FROM mascotas
            ORDER BY mascota_id
            """
        )
        return cursor.fetchall()


def registrar_mascota(conexion, datos):
    # datos: (nombre, especie, raza, anio_nacimiento, estado_salud, estado_adopcion, foto)
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO mascotas
                (nombre, especie, raza, anio_nacimiento, estado_salud, estado_adopcion, foto)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING mascota_id
            """,
            datos,
        )
        fila = cursor.fetchone()
    conexion.commit()
    return fila[0] if fila else None


def actualizar_mascota(conexion, mascota_id, datos):
    # datos: (nombre, especie, raza, anio_nacimiento, estado_adopcion, foto)
    nombre, especie, raza, anio_nacimiento, estado_adopcion, foto = datos
    estado_limpio = str(estado_adopcion).strip().upper().replace(" ", "_")

    with conexion.cursor() as cursor:
        cursor.execute(
            """
            UPDATE mascotas
            SET nombre = %s, especie = %s, raza = %s, anio_nacimiento = %s,
                estado_adopcion = %s, foto = %s
            WHERE mascota_id = %s
            """,
            (nombre, especie, raza, anio_nacimiento, estado_limpio, foto, mascota_id),
        )
        filas_actualizadas = cursor.rowcount
    conexion.commit()
    return filas_actualizadas


def actualizar_estado_salud(conexion, mascota_id, nuevo_estado):
    with conexion.cursor() as cursor:
        cursor.execute(
            """
            UPDATE mascotas
            SET estado_salud = %s
            WHERE mascota_id = %s
            RETURNING mascota_id
            """,
            (nuevo_estado, mascota_id),
        )
        fila = cursor.fetchone()
        if not fila:
            conexion.rollback()
            raise ValueError("La mascota indicada no existe.")
    conexion.commit()
    return "Estado de salud actualizado correctamente."


def eliminar_mascota(conexion, mascota_id):
    tablas_hijas = ["solicitudes_adopcion", "padrinos", "historial_medico"]

    with conexion.cursor() as cursor:
        try:
            cursor.execute("SELECT eliminar_mascota_proc(%s)", (mascota_id,))
            conexion.commit()
            return "Mascota eliminada correctamente."
        except psycopg2.Error:
            conexion.rollback()
            try:
                for tabla in tablas_hijas:
                    cursor.execute(
                        f"DELETE FROM {tabla} WHERE mascota_id = %s",
                        (mascota_id,),
                    )
                cursor.execute(
                    "DELETE FROM mascotas WHERE mascota_id = %s",
                    (mascota_id,),
                )
                conexion.commit()
                return "Mascota eliminada correctamente."
            except Exception:
                conexion.rollback()
                raise
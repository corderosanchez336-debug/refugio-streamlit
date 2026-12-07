import datetime
import io
import pandas as pd
import psycopg2
import streamlit as st
from PIL import Image

def procesar_foto(archivo_subido):
    """Convierte un archivo subido en Streamlit a bytes para columna BYTEA."""
    if archivo_subido is None:
        return None

    if isinstance(archivo_subido, (bytes, bytearray, memoryview)):
        return bytes(archivo_subido)

    contenido = (
        archivo_subido.getvalue()
        if hasattr(archivo_subido, "getvalue")
        else archivo_subido.read()
    )
    if not contenido:
        return None

    try:
        img = Image.open(io.BytesIO(contenido))
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.thumbnail((800, 800))
        salida = io.BytesIO()
        img.save(salida, format="JPEG", quality=85)
        return salida.getvalue()
    except Exception:
        return contenido


def calcular_edad_desde_anio(anio_nacimiento):
    """Calcula la edad aproximada en años a partir de un año de nacimiento."""
    if anio_nacimiento is None or anio_nacimiento == "":
        return "No especificada"

    try:
        anio = int(anio_nacimiento)
    except (ValueError, TypeError):
        return str(anio_nacimiento)

    anio_actual = datetime.datetime.now().year
    if anio < 1900 or anio > anio_actual:
        return "No especificada"

    edad = anio_actual - anio
    if edad == 0:
        return "Menos de 1 año"
    return f"{edad} {'año' if edad == 1 else 'años'}"


from conexion import DB_HOST, DB_NAME, DB_PORT, establecer_conexion
from donantes import (
    guardar_donante_completo,
    obtener_columnas_donante,
    obtener_totales_donantes,
)
from historial import consultar_historial, registrar_atencion
from mascotas import (
    actualizar_estado_salud,
    actualizar_mascota,
    eliminar_mascota,
    obtener_mascotas,
    obtener_mascotas_para_editar,
    registrar_mascota,
)
from solicitudes import (
    actualizar_estado_solicitud,
    obtener_ids_adoptantes,
    obtener_solicitudes,
    registrar_solicitud,
)
from causas import (
    obtener_avance_causas,
    obtener_causas_disponibles,
    registrar_causa,
)
from padrinos import (
    obtener_donantes_para_padrino,
    obtener_mascotas_para_padrino,
    obtener_padrinos_activos,
    registrar_padrino,
)
from donantes import (
    obtener_totales_donantes,
    obtener_columnas_donante,
    obtener_registro_donaciones,
    guardar_donante_completo,
)

# Configura el aspecto inicial de la página de Streamlit.
st.set_page_config(
    page_title="BD Refugio - MariaDB",
    page_icon="🐾",
    layout="wide",
)

# Estilos limpios y profesionales para tarjetas, métricas y carnet digital.
st.markdown(
    """
    <style>
    .main {
        background-color: #f8fafc;
    }
    div[data-testid="metric-container"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        padding: 14px 18px;
        border-radius: 12px;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }
    .carnet-box {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        color: #f8fafc;
        border-radius: 16px;
        padding: 24px;
        border: 1px solid #334155;
        box-shadow: 0 10px 24px rgba(15, 23, 42, 0.14);
        margin-bottom: 16px;
    }
    .carnet-tag {
        display: inline-block;
        background-color: #0ea5e9;
        color: #ffffff;
        font-size: 0.75rem;
        font-weight: 700;
        padding: 4px 10px;
        border-radius: 999px;
        letter-spacing: 0.5px;
    }
    .carnet-nombre {
        font-size: 1.65rem;
        font-weight: 700;
        margin: 10px 0 4px 0;
        color: #ffffff;
    }
    .carnet-meta {
        color: #cbd5e1;
        font-size: 0.95rem;
        margin-bottom: 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# Muestra mensajes comprensibles según el error devuelto por MariaDB.
def mostrar_error_conexion(error, contexto):
    codigo = error.args[0] if error.args else None
    if codigo == 1045:
        st.error("Usuario o contraseña incorrectos. Verifica tus credenciales.")
    elif codigo == 1049:
        st.error(f"No existe la base de datos '{DB_NAME}'.")
    elif codigo == 2003:
        st.error(
            f"No se pudo encontrar MariaDB en {DB_HOST}:{DB_PORT}. "
            "Verifica que el servidor esté iniciado y que el puerto sea correcto."
        )
    else:
        st.error(f"{contexto}: {error}")


# Muestra mensajes comprensibles según el error devuelto por PostgreSQL / Supabase.
def mostrar_error_conexion(error, contexto):
    pgcode = getattr(error, "pgcode", None)
    texto_error = str(error).lower()

    if pgcode == "28P01" or "authentication failed" in texto_error or "password authentication" in texto_error:
        st.error("Usuario o contraseña incorrectos. Verifica tus credenciales.")
    elif pgcode == "3D000" or f'database "{DB_NAME.lower()}" does not exist' in texto_error:
        st.error(f"No existe la base de datos '{DB_NAME}'.")
    elif isinstance(error, psycopg2.OperationalError):
        st.error(
            f"No se pudo conectar a PostgreSQL en {DB_HOST}:{DB_PORT}. "
            "Verifica tu conexión a internet, el host de Supabase y que el puerto sea correcto."
        )
    else:
        st.error(f"{contexto}: {error}")


# Ejecuta una operación de base de datos y cierra la conexión al terminar.
def ejecutar_bd(accion, contexto):
    """Abre una conexion, ejecuta accion(conexion) y la cierra.
    Devuelve (True, resultado) o (False, None) si hubo un error de PostgreSQL."""
    conexion = None
    try:
        conexion = establecer_conexion(
            st.session_state.usuario, st.session_state.contrasena
        )
        return True, accion(conexion)
    except psycopg2.Error as error:
        if conexion:
            conexion.rollback()
        mostrar_error_conexion(error, contexto)
        return False, None
    finally:
        if conexion:
            conexion.close()


# Obtiene catálogos desde MariaDB (con respaldo automático si aún no existen).
def obtener_catalogos(conexion):
    especies_default = ["PERRO", "GATO", "OTRO"]
    razas_default = {
        "PERRO": ["Mestizo", "Labrador", "Pastor Alemán", "Chihuahua", "Poodle"],
        "GATO": ["Mestizo", "Siamés", "Persa", "Angora"],
        "OTRO": ["Mestizo", "Conejo", "Hámster", "Ave"],
    }
    estados_default = ["DISPONIBLE", "EN PROCESO", "ADOPTADO", "NO DISPONIBLE"]

    try:
        with conexion.cursor() as cursor:
            cursor.execute("SELECT nombre FROM cat_especies ORDER BY nombre")
            filas_esp = [f[0] for f in cursor.fetchall()]
            especies = filas_esp if filas_esp else especies_default

            cursor.execute(
                """
                SELECT e.nombre, r.nombre
                FROM cat_razas r
                JOIN cat_especies e ON r.especie_id = e.id_especie
                ORDER BY r.nombre
                """
            )
            razas_por_especie = {esp: [] for esp in especies}
            for esp, raza in cursor.fetchall():
                razas_por_especie.setdefault(esp, []).append(raza)
            for esp in especies:
                if not razas_por_especie.get(esp):
                    razas_por_especie[esp] = razas_default.get(esp, ["Mestizo"])

            cursor.execute("SELECT nombre FROM cat_estados_adopcion ORDER BY nombre")
            filas_est = [f[0] for f in cursor.fetchall()]
            estados = filas_est if filas_est else estados_default

        return especies, razas_por_especie, estados
    except psycopg2.Error:
        return especies_default, razas_default, estados_default


# Guarda el estado del usuario mientras navega por la aplicación.
st.session_state.setdefault("autenticado", False)
st.session_state.setdefault("usuario", "")
st.session_state.setdefault("contrasena", "")
st.session_state.setdefault("confirmar_eliminacion_id", None)
st.session_state.setdefault("mensaje_flash", None)

# Pantalla de acceso: valida las credenciales de PostgreSQL / Supabase antes de mostrar el sistema.
if not st.session_state.autenticado:
    _, col_centro, _ = st.columns([1, 1.3, 1])
    with col_centro:
        st.markdown("<br>", unsafe_allow_html=True)
        st.title("Autenticación - refugio_bd🔐")
        st.markdown("Ingresa las credenciales de un usuario de PostgreSQL / Supabase.")

        with st.form("form_login"):
            usuario_input = st.text_input("Usuario SGBD")
            contrasena_input = st.text_input("Contraseña", type="password")
            submit_login = st.form_submit_button("Iniciar sesión", use_container_width=True)

        if submit_login:
            if not usuario_input.strip() or not contrasena_input:
                st.warning("Los campos no pueden estar vacíos.")
            else:
                conexion = None
                try:
                    conexion = establecer_conexion(
                        usuario_input.strip(), contrasena_input
                    )
                    st.session_state.autenticado = True
                    st.session_state.usuario = usuario_input.strip()
                    st.session_state.contrasena = contrasena_input
                    st.rerun()
                except psycopg2.Error as error:
                    mostrar_error_conexion(error, "No se pudo iniciar sesión")
                finally:
                    if conexion:
                        conexion.close()
else:
    # Menú principal disponible después de iniciar sesión.
    if st.sidebar.button("Cerrar sesión", use_container_width=True):
        st.session_state.autenticado = False
        st.session_state.usuario = ""
        st.session_state.contrasena = ""
        st.session_state.confirmar_eliminacion_id = None
        st.session_state.mensaje_flash = None
        st.rerun()

    st.sidebar.markdown(f"👤 **Usuario activo:** `{st.session_state.usuario}`")
    st.title("🐶 Sistema de Gestión - Refugio de Animales 🐾")
    menu = st.sidebar.selectbox(
        "Menú de opciones",
        [
            "Registrar Mascota",
            "Consultar Mascotas",
            "Editar / Eliminar",
            "Solicitudes de Adopción",
            "Historial Médico",
            "Carnet Digital",
            "Donantes",
            "Padrinos",
        ],
    )

    if st.session_state.mensaje_flash:
        tipo_flash, texto_flash = st.session_state.mensaje_flash
        if hasattr(st, tipo_flash):
            getattr(st, tipo_flash)(texto_flash)
        else:
            st.info(texto_flash)
        st.session_state.mensaje_flash = None

    anio_actual = datetime.date.today().year

    # Formulario para crear un registro de mascota con catálogos, año de nacimiento y foto.
    if menu == "Registrar Mascota":
        st.subheader("📄 Registrar una nueva mascota")
        ok_cat, catalogos = ejecutar_bd(obtener_catalogos, "No se pudieron cargar los catálogos")
        especies_cat, razas_por_esp, estados_cat = catalogos if ok_cat else (
            ["PERRO", "GATO", "OTRO"],
            {"PERRO": ["Mestizo"], "GATO": ["Mestizo"], "OTRO": ["Mestizo"]},
            ["DISPONIBLE", "EN PROCESO", "ADOPTADO", "NO DISPONIBLE"],
        )

        # Selector fuera del form para que la raza cambie según la especie elegida.
        col_esp, col_esp_extra = st.columns(2)
        especie_sel = col_esp.selectbox("Especie (catálogo)", especies_cat)
        razas_disponibles = list(dict.fromkeys(razas_por_esp.get(especie_sel, ["Mestizo"]) + ["Mestizo"]))

        with st.form("form_registro_mascota"):
            col_izq, col_der = st.columns([1.5, 1])

            with col_izq:
                nombre = st.text_input("Nombre de la mascota")
                c1, c2 = st.columns(2)
                raza = c1.selectbox("Raza (catálogo)", razas_disponibles)
                anio_nacimiento = c2.number_input(
                    "Año de nacimiento",
                    min_value=anio_actual - 25,
                    max_value=anio_actual,
                    value=anio_actual - 1,
                    step=1,
                )
                estado_salud = st.text_input("Estado de salud", value="En evaluación")
                estado_adopcion = st.selectbox("Estado de adopción (catálogo)", estados_cat)

            with col_der:
                foto_archivo = st.file_uploader(
                    "Fotografía de la mascota",
                    type=["jpg", "jpeg", "png"],
                )
                if foto_archivo:
                    st.image(foto_archivo, caption="Vista previa", use_container_width=True)

            submit_button = st.form_submit_button("Guardar registro", use_container_width=True)

        if submit_button:
            if not nombre.strip():
                st.warning("Por favor, ingresa el nombre de la mascota.")
            else:
                foto_bytes = procesar_foto(foto_archivo)
                ok_r, _ = ejecutar_bd(
                    lambda c: registrar_mascota(
                        c,
                        (
                            nombre.strip(),
                            especie_sel,
                            raza,
                            int(anio_nacimiento),
                            estado_salud.strip(),
                            estado_adopcion,
                            foto_bytes,
                        ),
                    ),
                    "No se pudo guardar la mascota",
                )
                if ok_r:
                    st.success(
                        f"¡Registro exitoso! '{nombre.strip()}' se guardó en la base de datos."
                    )

    # Permite actualizar los datos, foto o eliminar una mascota con confirmación.
    elif menu == "Editar / Eliminar":
        st.subheader("🛠️ Administrar mascotas")
        anio_actual = datetime.datetime.now().year
        if "confirmar_eliminacion_id" not in st.session_state:
            st.session_state.confirmar_eliminacion_id = None

        ok_m, mascotas = ejecutar_bd(
            obtener_mascotas_para_editar, "No se pudieron cargar las mascotas"
        )
        ok_cat, catalogos = ejecutar_bd(
            obtener_catalogos, "No se pudieron cargar los catálogos"
        )

        if ok_m and mascotas:
            especies_cat, razas_por_esp, estados_cat = catalogos if ok_cat else (
                ["PERRO", "GATO", "OTRO"],
                {"PERRO": ["Mestizo"], "GATO": ["Mestizo"], "OTRO": ["Mestizo"]},
                ["DISPONIBLE", "EN PROCESO", "ADOPTADO", "NO DISPONIBLE"],
            )

            mascotas_por_id = {mascota[0]: mascota for mascota in mascotas}
            mascota_id = st.selectbox(
                "Selecciona una mascota",
                list(mascotas_por_id),
                format_func=lambda identificador: (
                    f"{mascotas_por_id[identificador][1]} (ID {identificador})"
                ),
            )
            mascota = mascotas_por_id[mascota_id]
            foto_cruda = mascota[7] if len(mascota) > 7 else None
            foto_actual = (
                bytes(foto_cruda) if isinstance(foto_cruda, memoryview) else foto_cruda
            )

            with st.form("form_editar_mascota"):
                col_datos, col_img = st.columns([1.5, 1])

                with col_datos:
                    nombre_editado = st.text_input("Nombre", value=mascota[1])

                    especies = list(
                        dict.fromkeys(especies_cat + ([mascota[2]] if mascota[2] else []))
                    )
                    especie_actual = mascota[2] if mascota[2] in especies else especies[0]
                    especie_editada = st.selectbox(
                        "Especie", especies, index=especies.index(especie_actual)
                    )

                    razas_opc = list(
                        dict.fromkeys(
                            razas_por_esp.get(especie_editada, ["Mestizo"])
                            + ([mascota[3]] if mascota[3] else [])
                        )
                    )
                    raza_actual = mascota[3] if mascota[3] in razas_opc else razas_opc[0]
                    raza_editada = st.selectbox(
                        "Raza", razas_opc, index=razas_opc.index(raza_actual)
                    )

                    valor_bd = int(mascota[4]) if mascota[4] is not None else anio_actual
                    anio_inicial = (
                        (anio_actual - valor_bd) if valor_bd < 1900 else valor_bd
                    )
                    anio_minimo = min(anio_actual - 25, anio_inicial)

                    anio_editado = st.number_input(
                        "Año de nacimiento",
                        min_value=anio_minimo,
                        max_value=anio_actual,
                        step=1,
                        value=anio_inicial,
                    )
                    salud_editada = st.text_input(
                        "Estado de salud", value=mascota[5] or ""
                    )

                    estados = list(
                        dict.fromkeys(estados_cat + ([mascota[6]] if mascota[6] else []))
                    )
                    estado_actual = mascota[6] if mascota[6] in estados else estados[0]
                    estado_editado = st.selectbox(
                        "Estado de adopción",
                        estados,
                        index=estados.index(estado_actual),
                    )

                with col_img:
                    if foto_actual:
                        st.image(
                            foto_actual, caption="Foto actual", use_container_width=True
                        )
                    else:
                        st.info("Sin fotografía registrada.")
                    nueva_foto = st.file_uploader(
                        "Cambiar fotografía", type=["jpg", "jpeg", "png"]
                    )

                guardar_cambios = st.form_submit_button(
                    "Guardar cambios", use_container_width=True
                )

            if guardar_cambios:
                if not nombre_editado.strip():
                    st.warning("El nombre no puede estar vacío.")
                else:
                    foto_guardar = procesar_foto(nueva_foto) if nueva_foto else foto_actual
                    cambio_foto = nueva_foto is not None
                    cambio_salud = salud_editada.strip() != (mascota[5] or "")

                    ok_upd, filas_actualizadas = ejecutar_bd(
                        lambda c: actualizar_mascota(
                            c,
                            mascota_id,
                            (
                                nombre_editado.strip(),
                                especie_editada,
                                raza_editada,
                                int(anio_editado),
                                estado_editado,
                                foto_guardar,
                            ),
                        ),
                        "No se pudo actualizar la mascota",
                    )
                    if ok_upd:
                        if cambio_salud:
                            ejecutar_bd(
                                lambda c: actualizar_estado_salud(
                                    c, mascota_id, salud_editada.strip()
                                ),
                                "No se pudo actualizar el estado de salud",
                            )
                        if filas_actualizadas or cambio_salud or cambio_foto:
                            st.session_state.mensaje_flash = (
                                "success",
                                "Los cambios se guardaron correctamente.",
                            )
                            st.rerun()
                        else:
                            st.info("No hubo cambios que guardar.")

            st.divider()
            st.warning("Eliminar un registro es permanente.")
            if st.session_state.confirmar_eliminacion_id == mascota_id:
                st.error(
                    f"¿Confirmas que quieres eliminar a '{mascota[1]}' "
                    f"(ID {mascota_id})?"
                )
                confirmar, cancelar = st.columns(2)
                if confirmar.button("Sí, eliminar"):
                    ok_del, mensaje = ejecutar_bd(
                        lambda c: eliminar_mascota(c, mascota_id),
                        "No se pudo eliminar la mascota",
                    )
                    if ok_del:
                        st.session_state.confirmar_eliminacion_id = None
                        tipo = (
                            "success"
                            if mensaje.startswith("Mascota eliminada")
                            else "error"
                        )
                        st.session_state.mensaje_flash = (tipo, mensaje)
                        st.rerun()
                if cancelar.button("Cancelar"):
                    st.session_state.confirmar_eliminacion_id = None
                    st.rerun()
            elif st.button("Solicitar eliminación"):
                st.session_state.confirmar_eliminacion_id = mascota_id
                st.rerun()
        elif ok_m:
            st.info("Aún no hay mascotas para editar o eliminar.")

    # Muestra el listado, los conteos y los filtros de mascotas.
    elif menu == "Consultar Mascotas":
        st.subheader("📋 Lista de mascotas en el refugio")
        if st.button("Actualizar tabla"):
            st.rerun()

        ok, resultados = ejecutar_bd(
            obtener_mascotas, "No se pudieron cargar las mascotas"
        )
        if ok and resultados:
            df = pd.DataFrame(
                resultados,
                columns=[
                    "ID",
                    "Nombre",
                    "Especie",
                    "Raza",
                    "Año Nacimiento",
                    "Estado de Salud",
                    "Estado Adopción",
                    "Disponibilidad",
                    "Fecha Creación",
                ],
            )
            df["Edad Aprox."] = df["Año Nacimiento"].apply(calcular_edad_desde_anio)

            estados_normalizados = (
                df["Estado Adopción"]
                .fillna("")
                .astype(str)
                .str.upper()
                .str.replace("_", " ")
            )
            total, disponibles, en_proceso, adoptados = st.columns(4)
            total.metric("Total", len(df))
            disponibles.metric(
                "Disponibles", int((estados_normalizados == "DISPONIBLE").sum())
            )
            en_proceso.metric(
                "En proceso", int((estados_normalizados == "EN PROCESO").sum())
            )
            adoptados.metric(
                "Adoptados", int((estados_normalizados == "ADOPTADO").sum())
            )

            busqueda = st.text_input("Buscar por nombre")
            c_f1, c_f2 = st.columns(2)
            especies = ["Todas"] + sorted(df["Especie"].dropna().unique().tolist())
            estados = ["Todos"] + sorted(
                df["Estado Adopción"].dropna().unique().tolist()
            )
            especie_seleccionada = c_f1.selectbox("Filtrar por especie", especies)
            estado_seleccionado = c_f2.selectbox("Filtrar por adopción", estados)

            if busqueda:
                df = df[
                    df["Nombre"].astype(str).str.contains(
                        busqueda, case=False, na=False
                    )
                ]
            if especie_seleccionada != "Todas":
                df = df[df["Especie"] == especie_seleccionada]
            if estado_seleccionado != "Todos":
                df = df[df["Estado Adopción"] == estado_seleccionado]

            cols_mostrar = [
                "ID",
                "Nombre",
                "Especie",
                "Raza",
                "Año Nacimiento",
                "Edad Aprox.",
                "Estado de Salud",
                "Estado Adopción",
                "Disponibilidad",
                "Fecha Creación",
            ]
            st.caption(f"Mostrando {len(df)} mascota(s)")
            st.dataframe(df[cols_mostrar], use_container_width=True, hide_index=True)
        elif ok:
            st.info("Aún no hay registros guardados en la tabla de mascotas.")

    # Registra solicitudes y permite actualizar el estado del trámite.
    elif menu == "Solicitudes de Adopción":
        st.subheader("📝 Solicitudes de adopción")
        ok_m, mascotas = ejecutar_bd(
            obtener_mascotas, "No se pudieron cargar las mascotas"
        )
        ok_a, adoptantes = ejecutar_bd(
            obtener_ids_adoptantes, "No se pudieron cargar los adoptantes"
        )

        if ok_m and ok_a and mascotas and adoptantes:
            nombres = {m[0]: m[1] for m in mascotas}
            with st.form("form_solicitud"):
                adoptante_id = st.selectbox("ID del adoptante", adoptantes)
                mascota_sel = st.selectbox(
                    "Mascota",
                    list(nombres),
                    format_func=lambda i: f"{nombres[i]} (ID {i})",
                )
                enviar = st.form_submit_button("Registrar solicitud")
            if enviar:
                ok, mensaje = ejecutar_bd(
                    lambda c: registrar_solicitud(c, adoptante_id, mascota_sel),
                    "No se pudo registrar la solicitud",
                )
                if ok:
                    if mensaje.startswith("Solicitud registrada"):
                        st.success(mensaje)
                    else:
                        st.warning(mensaje)
        else:
            st.info("Se necesitan mascotas y adoptantes registrados.")

        ok_s, solicitudes = ejecutar_bd(
            obtener_solicitudes, "No se pudieron cargar las solicitudes"
        )
        if ok_s and solicitudes:
            st.dataframe(
                pd.DataFrame(
                    solicitudes,
                    columns=["ID", "Adoptante", "Mascota", "Fecha", "Estado trámite"],
                ),
                use_container_width=True,
                hide_index=True,
            )
            st.markdown("**Resolver una solicitud**")
            with st.form("form_resolver"):
                solicitud_id = st.selectbox(
                    "ID de la solicitud", [s[0] for s in solicitudes]
                )
                nuevo_estado = st.selectbox(
                    "Nuevo estado",
                    ["PENDIENTE", "EN_REVISION", "APROBADA", "RECHAZADA"],
                )
                resolver = st.form_submit_button("Actualizar solicitud")
            if resolver:
                ok, _ = ejecutar_bd(
                    lambda c: actualizar_estado_solicitud(
                        c, solicitud_id, nuevo_estado
                    ),
                    "No se pudo actualizar la solicitud",
                )
                if ok:
                    st.session_state.mensaje_flash = (
                        "success",
                        "Solicitud actualizada. El estado de adopción de la mascota "
                        "se sincronizó automáticamente.",
                    )
                    st.rerun()

    # Registra atenciones médicas (incluyendo fecha próxima) y consulta el historial.
    elif menu == "Historial Médico":
        st.subheader("🩺 Historial médico")
        ok, mascotas = ejecutar_bd(
            obtener_mascotas, "No se pudieron cargar las mascotas"
        )
        if ok and mascotas:
            nombres = {m[0]: m[1] for m in mascotas}
            mascota_hist = st.selectbox(
                "Mascota",
                list(nombres),
                format_func=lambda i: f"{nombres[i]} (ID {i})",
            )
            with st.form("form_atencion"):
                atencion = st.text_input("Atención médica")
                vacuna = st.text_input("Vacuna aplicada")
                c_f1, c_f2 = st.columns(2)
                fecha_aplicacion = c_f1.date_input(
                    "Fecha de vacunación / aplicación", value=datetime.date.today()
                )
                programar_proxima = c_f2.checkbox("Registrar fecha próxima", value=True)
                proxima_cita = c_f2.date_input(
                    "Fecha próxima",
                    value=datetime.date.today() + datetime.timedelta(days=365),
                    disabled=not programar_proxima,
                )
                observaciones = st.text_area("Observaciones")
                guardar_atencion = st.form_submit_button("Registrar atención")
            if guardar_atencion:
                if not atencion.strip():
                    st.warning("Indica la atención médica.")
                else:
                    prox_valor = proxima_cita if programar_proxima else None
                    ok_r, _ = ejecutar_bd(
                        lambda c: registrar_atencion(
                            c,
                            (
                                mascota_hist,
                                atencion.strip(),
                                vacuna.strip() or None,
                                fecha_aplicacion,
                                prox_valor,
                                observaciones.strip() or None,
                            ),
                        ),
                        "No se pudo registrar la atención",
                    )
                    if ok_r:
                        st.success(
                            "Atención registrada. El estado de salud de la mascota "
                            "se actualizó automáticamente."
                        )
            ok_h, resultado = ejecutar_bd(
                lambda c: consultar_historial(c, mascota_hist),
                "No se pudo consultar el historial",
            )
            if ok_h:
                columnas, filas = resultado
                if filas:
                    st.dataframe(
                        pd.DataFrame(filas, columns=columnas),
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.info("Esta mascota aún no tiene historial médico.")
        else:
            st.info("Aún no hay mascotas registradas.")

    # Carnet digital con foto, datos y control de fecha de vacunación y próxima fecha.
    elif menu == "Carnet Digital":
        st.subheader("🪪 Carnet Digital de Vacunación y Salud")
        ok_m, mascotas = ejecutar_bd(
            obtener_mascotas_para_editar, "No se pudieron cargar las mascotas"
        )
        if ok_m and mascotas:
            mascotas_map = {m[0]: m for m in mascotas}
            mascota_id_carnet = st.selectbox(
                "Selecciona una mascota para generar su carnet",
                list(mascotas_map),
                format_func=lambda i: f"{mascotas_map[i][1]} (ID {i})",
            )
            m = mascotas_map[mascota_id_carnet]
            foto_cruda = m[7] if len(m) > 7 else None
            foto_carnet = (
                bytes(foto_cruda)
                if isinstance(foto_cruda, (memoryview, bytearray))
                else foto_cruda
            )

            col_foto, col_ficha = st.columns([1, 2.2])
            with col_foto:
                if foto_carnet:
                    st.image(foto_carnet, caption=m[1], use_container_width=True)
                else:
                    st.info("Sin fotografía. Puedes subir una en 'Editar / Eliminar'.")

            with col_ficha:
                edad_legible = calcular_edad_desde_anio(m[4])
                st.markdown(
                    f"""
                    <div class="carnet-box">
                        <span class="carnet-tag">CARNET DIGITAL • REFUGIO</span>
                        <div class="carnet-nombre">{m[1]}</div>
                        <div class="carnet-meta">
                            ID: #{m[0]} &nbsp;|&nbsp; {m[2]} &nbsp;|&nbsp; Raza: {m[3] or 'Mestizo'} &nbsp;|&nbsp; {edad_legible}
                        </div>
                        <div style="font-size:0.92rem; color:#e2e8f0;">
                            <strong>Estado de salud:</strong> {m[5] or 'En evaluación'}<br>
                            <strong>Estado de adopción:</strong> {m[6]}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

            st.markdown("### 💉 Registro de Vacunas y Próximas Fechas")
            ok_h, resultado = ejecutar_bd(
                lambda c: consultar_historial(c, mascota_id_carnet),
                "No se pudo consultar el carnet",
            )
            if ok_h:
                columnas, filas = resultado
                if filas:
                    df_carnet = pd.DataFrame(filas, columns=columnas)
                    st.dataframe(df_carnet, use_container_width=True, hide_index=True)
                else:
                    st.info("Aún no hay vacunas o atenciones registradas en este carnet.")

            with st.expander("➕ Agregar vacuna / fecha próxima al carnet"):
                with st.form("form_carnet_rapido"):
                    atencion_c = st.text_input(
                        "Atención / Aplicación", value="Aplicación de vacuna"
                    )
                    vacuna_c = st.text_input("Nombre de la vacuna")
                    col_vc1, col_vc2 = st.columns(2)
                    fecha_vac = col_vc1.date_input(
                        "Fecha de vacunación", value=datetime.date.today()
                    )
                    fecha_prox = col_vc2.date_input(
                        "Fecha próxima",
                        value=datetime.date.today() + datetime.timedelta(days=365),
                    )
                    obs_c = st.text_area("Observaciones")
                    guardar_c = st.form_submit_button("Guardar en carnet")

                if guardar_c:
                    if not atencion_c.strip():
                        st.warning("Indica el tipo de atención.")
                    else:
                        ok_gc, _ = ejecutar_bd(
                            lambda c: registrar_atencion(
                                c,
                                (
                                    mascota_id_carnet,
                                    atencion_c.strip(),
                                    vacuna_c.strip() or None,
                                    fecha_vac,
                                    fecha_prox,
                                    obs_c.strip() or None,
                                ),
                            ),
                            "No se pudo guardar en el carnet",
                        )
                        if ok_gc:
                            st.session_state.mensaje_flash = (
                                "success",
                                "Registro añadido al carnet digital.",
                            )
                            st.rerun()
        elif ok_m:
            st.info("Aún no hay mascotas registradas.")

    # Consulta los totales aportados por cada donante y permite registrar nuevos donantes.
    elif menu == "Donantes":
        st.subheader("Registrar nuevo donante")
        ok_cols, columnas_don = ejecutar_bd(
            obtener_columnas_donante,
            "No se pudieron obtener los campos de donantes",
        )

        st.divider()
        st.subheader("Registro de donaciones realizadas")
        ok_reg, res_reg = ejecutar_bd(
            obtener_registro_donaciones,
            "No se pudo cargar el registro de donaciones",
        )
        if ok_reg and res_reg:
            cols_reg, filas_reg = res_reg
            if filas_reg:
                st.dataframe(
                    pd.DataFrame(filas_reg, columns=cols_reg),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Aún no hay donaciones registradas.")

        if ok_cols and columnas_don:
            ok_causas_sel, lista_causas = ejecutar_bd(
                obtener_causas_disponibles,
                "No se pudieron cargar las causas disponibles",
            )
            opciones_causas = {None: "Sin causa específica (general)"}
            if ok_causas_sel and lista_causas:
                for cid, cnombre in lista_causas:
                    opciones_causas[cid] = cnombre

            with st.form("form_donante_completo", clear_on_submit=True):
                valores_ingresados = {}

                for col in columnas_don:
                    campo = col["nombre"]
                    tipo = col["tipo"]
                    etiqueta = campo.replace("_", " ").capitalize()
                    if col["obligatorio"]:
                        etiqueta += " *"

                    if any(k in tipo for k in ("decimal", "float", "double")):
                        try:
                            val_def = (
                                float(col["default"])
                                if col["default"] is not None
                                else 0.0
                            )
                        except (ValueError, TypeError):
                            val_def = 0.0
                        valores_ingresados[campo] = st.number_input(
                            etiqueta,
                            value=val_def,
                            step=1.0,
                            key=f"don_{campo}",
                        )
                    elif "int" in tipo:
                        try:
                            val_def = (
                                int(col["default"])
                                if col["default"] is not None
                                else 0
                            )
                        except (ValueError, TypeError):
                            val_def = 0
                        valores_ingresados[campo] = st.number_input(
                            etiqueta,
                            value=val_def,
                            step=1,
                            key=f"don_{campo}",
                        )
                    elif "text" in tipo:
                        val_def = (
                            str(col["default"]) if col["default"] is not None else ""
                        )
                        valores_ingresados[campo] = st.text_area(
                            etiqueta,
                            value=val_def,
                            key=f"don_{campo}",
                        )
                    else:
                        val_def = (
                            str(col["default"]) if col["default"] is not None else ""
                        )
                        valores_ingresados[campo] = st.text_input(
                            etiqueta,
                            value=val_def,
                            key=f"don_{campo}",
                        )

                monto_inicial = st.number_input(
                    "Donación inicial (opcional)",
                    min_value=0.0,
                    value=0.0,
                    step=50.0,
                    format="%.2f",
                    key="don_monto_inicial",
                )
                metodo_pago = st.selectbox(
                    "Método de pago (si hay donación inicial)",
                    ["EFECTIVO", "TRANSFERENCIA", "TARJETA", "CHEQUE"],
                    key="don_metodo_pago",
                )
                causa_elegida = st.selectbox(
                    "Causa a la que va a donar (si hay donación inicial)",
                    options=list(opciones_causas.keys()),
                    format_func=lambda x: opciones_causas[x],
                    key="don_causa_id",
                )
                guardar = st.form_submit_button("Guardar donante")

            if guardar:
                causa_a_guardar = causa_elegida if monto_inicial > 0 else None
                ok_save, nuevo_id = ejecutar_bd(
                    lambda conn: guardar_donante_completo(
                        conn,
                        valores_ingresados,
                        monto_inicial,
                        metodo_pago,
                        causa_a_guardar,
                    ),
                    "No se pudo guardar el donante",
                )
                if ok_save:
                    st.success(f"Donante registrado correctamente (ID: {nuevo_id}).")
                    st.rerun()

        st.divider()
        st.subheader("Total donado por donante")
        ok, donantes = ejecutar_bd(
            obtener_totales_donantes, "No se pudieron cargar los donantes"
        )
        if ok and donantes:
            st.dataframe(
                pd.DataFrame(donantes, columns=["ID", "Donante", "Total donado"]),
                use_container_width=True,
                hide_index=True,
            )
        elif ok:
            st.info("Aún no hay donantes registrados.")

    elif menu == "Padrinos":
        st.subheader("Registrar nuevo padrino")

        ok_d, donantes_pad = ejecutar_bd(
            obtener_donantes_para_padrino,
            "No se pudieron cargar los donantes",
        )
        ok_m, mascotas_pad = ejecutar_bd(
            obtener_mascotas_para_padrino,
            "No se pudieron cargar las mascotas",
        )

        if ok_d and donantes_pad and ok_m and mascotas_pad:
            opciones_don = {did: label for did, label in donantes_pad}
            opciones_mas = {mid: label for mid, label in mascotas_pad}

            with st.form("form_padrino", clear_on_submit=True):
                donante_sel = st.selectbox(
                    "Donante",
                    options=list(opciones_don.keys()),
                    format_func=lambda x: opciones_don[x],
                )
                mascota_sel = st.selectbox(
                    "Mascota a apadrinar",
                    options=list(opciones_mas.keys()),
                    format_func=lambda x: opciones_mas[x],
                )
                aporte_mensual = st.number_input(
                    "Aporte mensual",
                    min_value=0.0,
                    value=500.0,
                    step=50.0,
                    format="%.2f",
                )
                estatus_pad = st.selectbox(
                    "Estatus",
                    ["ACTIVO", "INACTIVO"],
                )
                guardar_pad = st.form_submit_button("Guardar padrino")

            if guardar_pad:
                ok_save_pad, nuevo_pad_id = ejecutar_bd(
                    lambda conn: registrar_padrino(
                        conn,
                        donante_sel,
                        mascota_sel,
                        aporte_mensual,
                        estatus_pad,
                    ),
                    "No se pudo registrar el padrino",
                )
                if ok_save_pad:
                    st.success(f"Padrino registrado correctamente (ID: {nuevo_pad_id}).")
                    st.rerun()
        else:
            st.warning(
                "Asegúrate de tener al menos un donante y una mascota registrados para crear un apadrinamiento."
            )

        st.divider()
        st.subheader("Padrinos activos / registrados")
        ok_pad_list, res_pad = ejecutar_bd(
            obtener_padrinos_activos,
            "No se pudo cargar el listado de padrinos",
        )
        if ok_pad_list and res_pad:
            cols_pad, filas_pad = res_pad
            if filas_pad:
                st.dataframe(
                    pd.DataFrame(filas_pad, columns=cols_pad),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("Aún no hay padrinos registrados.")
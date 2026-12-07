import os
import psycopg2
import streamlit as st


def _obtener_secreto(clave_secrets, clave_env, defecto=""):
  try:
    if "supabase" in st.secrets and clave_secrets in st.secrets["supabase"]:
      return st.secrets["supabase"][clave_secrets]
  except Exception:
    pass
  return os.getenv(clave_env, defecto)


DB_HOST = _obtener_secreto(
    "host", "REFUGIO_DB_HOST", "aws-2-us-east-1.pooler.supabase.com"
)
DB_PORT = int(_obtener_secreto("port", "REFUGIO_DB_PORT", "6543"))
DB_NAME = _obtener_secreto("dbname", "REFUGIO_DB_NAME", "postgres")
DB_USER = _obtener_secreto(
    "user", "REFUGIO_DB_USER", "postgres.hwqzrtwolirlwokcpvjo"
)
DB_PASSWORD = _obtener_secreto("password", "REFUGIO_DB_PASSWORD", "")


def establecer_conexion(usuario=None, contrasena=None):
  return psycopg2.connect(
      host=DB_HOST,
      user=usuario if usuario is not None else DB_USER,
      password=contrasena if contrasena is not None else DB_PASSWORD,
      dbname=DB_NAME,
      port=DB_PORT,
      sslmode="require",
      connect_timeout=5,
  )
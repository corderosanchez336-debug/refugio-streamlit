@echo off
cd /d "%~dp0"
set "REFUGIO_DB_HOST=aws-2-us-east-1.pooler.supabase.com"
set "REFUGIO_DB_PORT=6543"
set "REFUGIO_DB_NAME=postgres"
python -m streamlit run "%~dp0refugio_bd.py"
if errorlevel 1 pause
#!/bin/sh
# Inicializacion del contenedor PostgreSQL (solo la primera vez que se crea el volumen).
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
  -v owner_pw="'$FRI_OWNER_PASSWORD'" -v app_pw="'$FRI_APP_PASSWORD'" -v bi_pw="'$FRI_BI_PASSWORD'" \
  -f /sql/00_roles_y_base.sql

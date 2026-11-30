-- =====================================================================
-- Financial Risk Intelligence - Roles y base de datos (PostgreSQL local)
-- Ejecutar como superusuario UNA sola vez:
--   psql -h localhost -p 5434 -U fri_admin -d postgres \
--        -v owner_pw="'...'" -v app_pw="'...'" -v bi_pw="'...'" -f sql/00_roles_y_base.sql
-- Principio de minimo privilegio:
--   fri_owner : duenio del esquema, ejecuta migraciones (DDL).
--   fri_app   : usuario de la API/ETL. Solo DML (SELECT/INSERT/UPDATE/DELETE) en public.
--   fri_bi    : Power BI. Solo SELECT sobre el esquema "bi" (vistas).
-- En Supabase NO se ejecuta este script: ver docs/10_despliegue.md.
-- =====================================================================
\set ON_ERROR_STOP on

SELECT format('CREATE ROLE fri_owner LOGIN PASSWORD %s', :'owner_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fri_owner') \gexec
SELECT format('CREATE ROLE fri_app LOGIN PASSWORD %s CONNECTION LIMIT 40', :'app_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fri_app') \gexec
SELECT format('CREATE ROLE fri_bi LOGIN PASSWORD %s CONNECTION LIMIT 10', :'bi_pw')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fri_bi') \gexec

SELECT 'CREATE DATABASE fri OWNER fri_owner ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'fri') \gexec
SELECT 'CREATE DATABASE fri_test OWNER fri_owner ENCODING ''UTF8'''
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'fri_test') \gexec

\connect fri
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO fri_owner;
GRANT USAGE ON SCHEMA public TO fri_app;
CREATE SCHEMA IF NOT EXISTS bi AUTHORIZATION fri_owner;
GRANT USAGE ON SCHEMA bi TO fri_bi;
ALTER DEFAULT PRIVILEGES FOR ROLE fri_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO fri_app;
ALTER DEFAULT PRIVILEGES FOR ROLE fri_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO fri_app;
ALTER DEFAULT PRIVILEGES FOR ROLE fri_owner IN SCHEMA bi
    GRANT SELECT ON TABLES TO fri_bi;
ALTER DEFAULT PRIVILEGES FOR ROLE fri_owner IN SCHEMA bi
    GRANT SELECT ON TABLES TO fri_app;
GRANT USAGE ON SCHEMA bi TO fri_app;
ALTER ROLE fri_bi SET default_transaction_read_only = on;
ALTER ROLE fri_bi SET statement_timeout = '60s';

\connect fri_test
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO fri_owner;
CREATE SCHEMA IF NOT EXISTS bi AUTHORIZATION fri_owner;

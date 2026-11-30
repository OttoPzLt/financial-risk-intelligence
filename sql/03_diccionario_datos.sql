-- Diccionario de datos generado desde el catalogo de PostgreSQL (siempre sincronizado con el esquema real).
-- Columnas, tipos, nulabilidad y valores por defecto de todas las tablas del esquema public.
SELECT c.table_name AS tabla, c.ordinal_position AS orden, c.column_name AS columna, c.data_type AS tipo,
       c.is_nullable AS admite_nulos, c.column_default AS valor_por_defecto
FROM information_schema.columns c
JOIN information_schema.tables t ON t.table_name = c.table_name AND t.table_schema = c.table_schema
WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE'
ORDER BY c.table_name, c.ordinal_position;

-- Claves primarias, foraneas, unicas y restricciones CHECK.
SELECT tc.table_name AS tabla, tc.constraint_name AS restriccion, tc.constraint_type AS tipo,
       pg_get_constraintdef(pc.oid) AS definicion
FROM information_schema.table_constraints tc
JOIN pg_constraint pc ON pc.conname = tc.constraint_name
JOIN pg_namespace n ON n.oid = pc.connamespace AND n.nspname = tc.table_schema
WHERE tc.table_schema = 'public'
ORDER BY tc.table_name, tc.constraint_type;

-- Indices existentes.
SELECT tablename AS tabla, indexname AS indice, indexdef AS definicion
FROM pg_indexes WHERE schemaname = 'public' ORDER BY tablename, indexname;

-- Vistas de reporteria (esquema bi).
SELECT table_name AS vista FROM information_schema.views WHERE table_schema = 'bi' ORDER BY table_name;

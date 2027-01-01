-- Database initialisation executed once by the postgres container on first
-- boot (via docker-entrypoint-initdb.d). We keep one database per service so
-- service-level RBAC and migrations can be controlled independently.
 
CREATE DATABASE orderdb;
CREATE DATABASE paymentdb;
CREATE DATABASE frauddb;
 
-- Extensions shared across DBs
\c orderdb
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;
 
\c paymentdb
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
 
\c frauddb
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
 
 
 
 
 
 
 
 
 
 
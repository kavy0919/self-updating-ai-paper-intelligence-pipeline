-- Airflow uses POSTGRES_DB (airflow_db) created by default.
-- Here we create our dedicated application database for arXiv papers.
CREATE DATABASE papers_db OWNER pipeline_user;

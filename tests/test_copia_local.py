"""The production copy must dump from Neon's direct host and never from the pooler (pg_dump breaks there)."""
from src.db.copia_local import url_libpq_direta


def test_pooled_neon_url_becomes_direct_libpq_url():
    url = "postgresql+psycopg2://u:p%40ss@ep-x-123-pooler.sa-east-1.aws.neon.tech/neondb?sslmode=require"
    out = url_libpq_direta(url)
    assert out.startswith("postgresql://u:p%40ss@ep-x-123.sa-east-1.aws.neon.tech/neondb")
    assert "sslmode=require" in out and "-pooler" not in out and "psycopg2" not in out


def test_non_neon_url_keeps_its_host():
    assert url_libpq_direta("postgresql://a:b@localhost:5432/db") == "postgresql://a:b@localhost:5432/db"

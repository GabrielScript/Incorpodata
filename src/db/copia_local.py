"""Copy the production database (Neon) into the local PostGIS container, to rehearse migrations.

The copy goes to its own database (default `incorpodata_prod`) inside the docker-compose
`postgis` service; the dev database from .env (POSTGRES_DB) is never touched. Production is only
read (pg_dump). The production URL is read in memory from the Cloud Run service (or from
PROD_DATABASE_URL) and reaches the container through an environment variable, never argv, a file
or a log. pg_dump/pg_restore run inside the container so their major version matches the server
(18), which pg_dump requires.

    docker compose up -d postgis
    python -m src.db.copia_local                 # (re)creates incorpodata_prod from Neon
    python -m src.db.copia_local --banco ensaio  # another local database name

Then point a migration rehearsal at postgresql://<POSTGRES_USER>:<POSTGRES_PASSWORD>@localhost:5432/incorpodata_prod.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

CONTAINER = "incorpodata-postgis"
DUMP = "/tmp/prod.dump"
_NOME_OK = re.compile(r"^[a-z_][a-z0-9_]*$")
# Row counts per table, used to check the copy against the source.
_CONTAGENS = """
SELECT n.nspname || '.' || c.relname
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind = 'r' AND n.nspname NOT IN ('pg_catalog', 'information_schema', 'neon', 'neon_auth')
  AND NOT (n.nspname = 'public' AND c.relname = 'spatial_ref_sys')
ORDER BY 1
"""


def url_producao() -> str:
    url = os.getenv("PROD_DATABASE_URL")
    if url:
        return url
    from src.scrapers.portais.banco import _database_url_do_cloud_run

    return _database_url_do_cloud_run()


def url_libpq_direta(url: str) -> str:
    """libpq URL (no SQLAlchemy driver suffix) on Neon's direct host: pg_dump must not use the pooler."""
    u = make_url(url).set(drivername="postgresql")
    if u.host and "-pooler" in u.host:
        u = u.set(host=u.host.replace("-pooler", ""))
    return u.render_as_string(hide_password=False)


def _docker(args: list[str], env: dict[str, str] | None = None) -> None:
    subprocess.run(["docker", *args], check=True, env={**os.environ, **(env or {})})


def _sh(cmd: str, env_vars: tuple[str, ...] = (), env: dict[str, str] | None = None) -> None:
    """Shell command inside the container; env_vars are passed by NAME (values come from `env`)."""
    flags = [x for v in env_vars for x in ("-e", v)]
    _docker(["exec", *flags, CONTAINER, "sh", "-c", cmd], env=env)


def contagens(url: str) -> dict[str, int]:
    engine = create_engine(url)
    with engine.connect() as conn:
        tabelas = [r[0] for r in conn.execute(text(_CONTAGENS))]
        return {t: conn.execute(text(f'SELECT count(*) FROM {t}')).scalar_one() for t in tabelas}


def copiar(banco: str) -> None:
    if not _NOME_OK.match(banco):
        raise SystemExit(f"invalid database name: {banco!r}")
    usuario = os.getenv("POSTGRES_USER", "terraiq")
    senha = os.getenv("POSTGRES_PASSWORD", "terraiq")
    if banco == os.getenv("POSTGRES_DB", "terraiq"):
        raise SystemExit("refusing to overwrite the dev database (POSTGRES_DB); pick another --banco")
    prod = url_producao()
    t0 = time.time()
    print(f"dumping production (read-only) into the container ... target database: {banco}")
    # neon_auth: Neon's own schema (Neon Auth), not ours; it does not exist off Neon.
    _sh(f'pg_dump "$PGURL" -Fc --no-owner --no-privileges --exclude-schema neon_auth -f {DUMP}', ("PGURL",),
        {"PGURL": url_libpq_direta(prod)})
    _sh(f'dropdb -U "$POSTGRES_USER" --if-exists {banco} && createdb -U "$POSTGRES_USER" {banco}')
    # Neon writes a column option of its own (ALTER ... SET (pg_attver=N)) that stock Postgres rejects;
    # it carries no data, so those lines are dropped and the rest replays as SQL, stopping on any error.
    _sh(f"set -o pipefail; pg_restore -f - --no-owner --no-privileges {DUMP} | sed '/SET (pg_attver=/d' | "
        f'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d {banco} > /dev/null && rm -f {DUMP}')
    print(f"restored in {time.time() - t0:.0f}s; comparing row counts ...")
    local = f"postgresql+psycopg2://{usuario}:{senha}@localhost:5432/{banco}"
    origem, copia = contagens(prod), contagens(local)
    diferentes = {t: (origem.get(t), copia.get(t)) for t in origem.keys() | copia.keys() if origem.get(t) != copia.get(t)}
    print(f"{len(origem)} tables, {sum(origem.values()):,} rows in production")
    if diferentes:
        raise SystemExit(f"copy differs from production: {diferentes}")
    print(f"copy matches production table by table: {local.replace(senha, '***')}")


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    os.environ.pop("DATABASE_URL", None)  # .env's is the local dev DB; production comes from Cloud Run
    ap = argparse.ArgumentParser(description="Copies production (Neon) into the local PostGIS container")
    ap.add_argument("--banco", default="incorpodata_prod", help="local database to (re)create")
    copiar(ap.parse_args().banco)


if __name__ == "__main__":
    main()

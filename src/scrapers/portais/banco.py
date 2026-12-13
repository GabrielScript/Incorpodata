"""Database engine for the scheduled collector, without a secret on disk.

Uses DATABASE_URL when set; otherwise reads it IN MEMORY from the Cloud Run service's env
with the gcloud CLI already logged in on this machine (never written to a file or log).
"""
from __future__ import annotations

import json
import os
import subprocess

from sqlalchemy.engine import Engine

SERVICO = "incorpodata"
REGIAO = "southamerica-east1"
PROJETO = "incorpodata-app"


def _database_url_do_cloud_run() -> str:
    # shell=True: on Windows gcloud is gcloud.cmd, which subprocess only finds through the shell.
    saida = subprocess.run(
        f"gcloud run services describe {SERVICO} --region {REGIAO} --project {PROJETO} --format=json",
        shell=True, capture_output=True, text=True, check=True,
    ).stdout
    env = json.loads(saida)["spec"]["template"]["spec"]["containers"][0]["env"]
    return next(e["value"] for e in env if e["name"] == "DATABASE_URL")


def engine_producao() -> Engine:
    from src.db.database import get_engine

    if not os.getenv("DATABASE_URL"):
        os.environ["DATABASE_URL"] = _database_url_do_cloud_run()
    return get_engine()


def engine_neon() -> Engine:
    """Always the production database (Cloud Run's DATABASE_URL), whatever DATABASE_URL says here.

    For `--prod` / `--destino-prod` flags, which run with DATABASE_URL pointing at the local copy.
    The URL stays in memory: not written to the environment, a file or a log.
    """
    from src.db.database import get_engine

    return get_engine(_database_url_do_cloud_run())

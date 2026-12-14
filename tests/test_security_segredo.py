"""Session key: on Cloud Run the app refuses to start without a real JWT_SECRET (fail closed)."""
from __future__ import annotations

import pytest

from src.api.security import JWT_SECRET_DEV, segredo_jwt

FORTE = "x" * 64


def test_local_sem_segredo_usa_o_de_dev():
    assert segredo_jwt({}) == JWT_SECRET_DEV
    assert segredo_jwt({"JWT_SECRET": FORTE}) == FORTE


@pytest.mark.parametrize("valor", [None, "", "   ", JWT_SECRET_DEV, "curto-demais"])
def test_cloud_run_sem_segredo_forte_nao_sobe(valor):
    env = {"K_SERVICE": "incorpodata"}
    if valor is not None:
        env["JWT_SECRET"] = valor
    with pytest.raises(RuntimeError):
        segredo_jwt(env)


def test_cloud_run_com_segredo_forte_sobe():
    assert segredo_jwt({"K_SERVICE": "incorpodata", "JWT_SECRET": FORTE}) == FORTE

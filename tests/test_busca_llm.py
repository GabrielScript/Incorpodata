"""DeepSeek interpreter: masking, constant system prompt, JSON parsing and the rule fallback."""
from __future__ import annotations

import json

import pytest
import requests

from src.busca import llm

BAIRROS = ["Bessa", "Manaíra", "Cabo Branco"]


class _Resp:
    def __init__(self, conteudo: str, status: int = 200):
        self.status_code = status
        self._conteudo = conteudo

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    def json(self) -> dict:
        return {"choices": [{"message": {"content": self._conteudo}, "finish_reason": "stop"}]}


class _Post:
    """Records each call and answers from a queue."""

    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas: list[dict] = []

    def __call__(self, url, *, headers, json, timeout):  # noqa: A002 - mirrors requests.post
        self.chamadas.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def _chave(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-teste")
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)


def test_mascarar_email_cpf_cnpj_e_telefone():
    t = llm.mascarar(
        "sou joao@construtora.com.br, CPF 123.456.789-09, CNPJ 12.345.678/0001-95, fone (83) 99876-5432; "
        "terreno de 1.000 m²"
    )
    assert "joao@" not in t and "123.456.789-09" not in t and "12.345.678/0001-95" not in t
    assert "99876-5432" not in t
    assert "1.000 m²" in t


def test_system_prompt_e_identico_entre_chamadas_e_traz_os_bairros():
    a, b = llm.system_prompt(BAIRROS), llm.system_prompt(list(BAIRROS))
    assert a == b
    assert "Manaíra" in a and "json" in a.lower()


def test_resposta_valida_vira_criterios_do_deepseek():
    post = _Post(_Resp(json.dumps({"bairros": ["Bessa"], "area_min": 1000, "entendi": "Bessa, 1.000 m²+"})))
    c, fonte = llm.interpretar("terreno no Bessa", BAIRROS, post=post)
    assert fonte == "deepseek"
    assert c.bairros == ["Bessa"] and c.area_min == 1000 and c.entendi == "Bessa, 1.000 m²+"
    enviado = post.chamadas[0]["json"]
    assert enviado["model"] == "deepseek-flash"
    assert enviado["response_format"] == {"type": "json_object"}
    assert enviado["temperature"] == 0 and enviado["max_tokens"] == 600
    assert post.chamadas[0]["timeout"] == llm.TIMEOUT_S


def test_modelo_vem_do_env(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-v4-pro")
    post = _Post(_Resp('{"bairros": []}'))
    llm.interpretar("qualquer", BAIRROS, post=post)
    assert post.chamadas[0]["json"]["model"] == "deepseek-v4-pro"


def test_texto_enviado_e_mascarado_e_so_o_prompt():
    post = _Post(_Resp('{"bairros": []}'))
    llm.interpretar("me liga 83 99876-5432, terreno no Bessa", BAIRROS, post=post)
    msgs = post.chamadas[0]["json"]["messages"]
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "99876-5432" not in msgs[1]["content"]


def test_conteudo_em_branco_tenta_de_novo_e_depois_cai_nas_regras():
    post = _Post(_Resp("   "), _Resp("   "))
    c, fonte = llm.interpretar("terreno no Bessa perto da praia", BAIRROS, post=post)
    assert fonte == "regras" and len(post.chamadas) == 2
    assert c.bairros == ["Bessa"] and c.pesos.mar == 3


def test_timeout_cai_nas_regras():
    post = _Post(requests.Timeout("lento"))
    _, fonte = llm.interpretar("terreno no Bessa", BAIRROS, post=post)
    assert fonte == "regras"


def test_erro_http_e_json_com_tipo_errado_caem_nas_regras():
    assert llm.interpretar("x", BAIRROS, post=_Post(_Resp("{}", status=500)))[1] == "regras"
    assert llm.interpretar("x", BAIRROS, post=_Post(_Resp('{"area_min": "muito"}')))[1] == "regras"
    assert llm.interpretar("x", BAIRROS, post=_Post(_Resp("[1, 2]")))[1] == "regras"


def test_sem_chave_nem_chama_a_api(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    post = _Post()
    _, fonte = llm.interpretar("terreno no Bessa", BAIRROS, post=post)
    assert fonte == "regras" and post.chamadas == []


def test_criterios_do_modelo_sao_saneados_e_ganham_resumo_se_vier_vazio():
    post = _Post(_Resp('{"bairros": ["Bairro Falso", "manaira"], "area_min": 3000, "area_max": 1000}'))
    c, _ = llm.interpretar("x", BAIRROS, post=post)
    assert c.bairros == ["Manaíra"] and (c.area_min, c.area_max) == (1000, 3000)
    assert c.entendi.startswith("Terrenos vagos em Manaíra")


@pytest.mark.parametrize("texto", [
    "terreno de 1000-2000 m2 no Bessa",
    "entre 2000-3000 m² perto da praia",
    "de 2500 3500 metros quadrados",
    "orçamento 3000-4000 mil",
])
def test_mascarar_nao_come_faixa_de_area_ou_dinheiro(texto):
    assert llm.mascarar(texto) == texto


@pytest.mark.parametrize("fone", ["3222-1234", "(83) 99876-5432", "83 3222.1234", "98765 4321"])
def test_mascarar_ainda_tira_telefone(fone):
    assert "[telefone]" in llm.mascarar(f"me liga no {fone} sobre o terreno")


class _RespBruta(_Resp):
    def __init__(self, corpo):
        super().__init__("")
        self._corpo = corpo

    def json(self):
        return self._corpo


@pytest.mark.parametrize("corpo", [
    {"choices": [{"message": None}]},
    {"choices": [None]},
    {"choices": "x"},
    {"choices": [{"message": {"content": 42}}]},
    [1, 2],
    "texto",
])
def test_resposta_com_formato_estranho_cai_nas_regras(corpo):
    _, fonte = llm.interpretar("terreno no Bessa", BAIRROS, post=_Post(_RespBruta(corpo)))
    assert fonte == "regras"

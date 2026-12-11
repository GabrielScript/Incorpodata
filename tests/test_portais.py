"""Collector parsers and load rules (pure; synthetic pages, no network, no DB)."""
import json

from src.scrapers.portais.carga import linha_de_base, portal_completo, snapshot_anterior
from src.scrapers.portais.parse import (
    TIPO_TERRENO,
    pagina_bloqueada,
    parse_grupozap,
    parse_imovelweb,
    parse_olx,
)


def _flight(payload: str) -> str:
    """Wrap a text the way Next.js streams it: self.__next_f.push([1, "<text>"])."""
    return f"<script>self.__next_f.push({json.dumps([1, payload])})</script>"


_ZAP_ITEM = {
    "id": "111",
    "externalId": "EXT1",
    "title": "Casa de condomínio para comprar com 300 m²",
    "href": "https://www.zapimoveis.com.br/imovel/111",
    "business": "SALE",
    "prices": {"sale": {"value": 300000, "iptu": 200}, "rental": None},
    "address": {
        "city": "João Pessoa", "neighborhood": "Altiplano Cabo Branco", "street": "Rua X",
        "isApproximateLocation": False, "coordinates": {"latitude": -7.13, "longitude": -34.82},
    },
    "amenities": {"usableAreas": [300]},
    "unitTypeExtra": {"unitType": "ALLOTMENT_LAND", "unitSubType": "CONDOMINIUM"},
    "advertiser": {"name": "Fulano", "phoneNumbers": ["83999990000"], "whatsAppNumber": "83999990000"},
}


def test_grupozap_le_preco_novo_area_tipo_e_total():
    outro = {**_ZAP_ITEM, "id": "222", "address": {**_ZAP_ITEM["address"], "city": "Cabedelo"}}
    html = _flight(
        json.dumps({"listings": [_ZAP_ITEM, outro]})[1:-1]
        + ',"uriPagination":{"page":1,"from":0,"size":30,"total":381}'
    )
    regs, total = parse_grupozap(html, "zap")
    assert total == 381
    assert [r["id"] for r in regs] == ["111"]  # Cabedelo is out
    r = regs[0]
    assert (r["price"], r["area_min"], r["type"]) == (300000, 300, TIPO_TERRENO)
    assert r["neighborhood"] == "Altiplano Cabo Branco" and r["lat"] == -7.13


def test_grupozap_nao_copia_contato_do_anunciante():
    regs, _ = parse_grupozap(_flight(json.dumps({"listings": [_ZAP_ITEM]})[1:-1]), "zap")
    texto = json.dumps(regs)
    assert "83999990000" not in texto and "Fulano" not in texto


def test_grupozap_apartamento_pelo_titulo():
    apto = {**_ZAP_ITEM, "title": "Apartamento para comprar com 80 m²", "unitTypeExtra": {}}
    regs, _ = parse_grupozap(_flight(json.dumps({"listings": [apto]})[1:-1]), "zap")
    assert regs[0]["type"] == "Apartamento"


def _olx_ad(list_id: int, tipo: str, municipio: str = "João Pessoa") -> dict:
    return {
        "listId": list_id, "subject": "Terreno", "priceValue": "R$ 599.000",
        "url": f"https://pb.olx.com.br/x-{list_id}",
        "locationDetails": {"municipality": municipio, "neighbourhood": "Jaguaribe"},
        "properties": [
            {"name": "category", "value": "Terrenos, sítios e fazendas"},
            {"name": "real_estate_type", "value": tipo},
            {"name": "size", "value": "360m²"},
        ],
        "transactionalSellerName": "vendedor.x",
    }


def test_olx_terreno_fazenda_e_municipio():
    ads = [_olx_ad(1, "Terrenos"), _olx_ad(2, "Fazendas"), _olx_ad(3, "Terrenos", "Santa Rita")]
    html = _flight(json.dumps({"ads": ads})[1:-1] + ',"totalOfAds":984')
    regs, total = parse_olx(html)
    assert total == 984
    tipos = {r["id"]: r["type"] for r in regs}
    assert tipos == {"1": TIPO_TERRENO, "2": "Fazendas"}
    assert regs[0]["price"] == 599000 and regs[0]["area_min"] == 360
    assert "vendedor.x" not in json.dumps(regs)


def _iw_card(id_: str, preco: str, area: str, local: str) -> str:
    return (
        f'<div data-qa="posting PROPERTY" data-id="{id_}" data-posting-type="PROPERTY" '
        f'data-to-posting="/propriedades/terreno-{id_}.html?n_src=Listado">'
        f'<h2 data-qa="POSTING_CARD_PRICE">{preco}</h2>'
        f'<h3 data-qa="POSTING_CARD_FEATURES"><span>{area} m² tot.</span></h3>'
        f'<h4 class="postingLocations-module__location-address x">R. Y 96</h4>'
        f'<h4 data-qa="POSTING_CARD_LOCATION">{local}</h4></div>'
    )


def test_imovelweb_cartoes():
    html = (
        '<script type="application/ld+json">{"offers":{"offerCount":"210"}}</script>'
        + _iw_card("10", "R$ 4.500.000", "1310", "Estados, João Pessoa")
        + _iw_card("11", "Consulte o preço", "500", "Bessa, João Pessoa")
        + _iw_card("12", "R$ 200.000", "300", "Centro, Cabedelo")
    )
    regs, total = parse_imovelweb(html, TIPO_TERRENO)
    assert total == 210
    assert len(regs) == 1
    r = regs[0]
    assert (r["id"], r["price"], r["area_min"], r["neighborhood"]) == ("10", 4500000, 1310, "Estados")
    assert r["url"] == "https://www.imovelweb.com.br/propriedades/terreno-10.html"


def test_pagina_bloqueada():
    assert pagina_bloqueada("Attention Required! | Cloudflare", 403)
    assert pagina_bloqueada("Um momento…", 200)
    assert not pagina_bloqueada("210 Terrenos à venda em João Pessoa, PB - Imovelweb", 200)


def test_portal_completo_falha_fechado():
    assert portal_completo(True, 380, None)
    assert portal_completo(True, 300, 381)
    assert not portal_completo(False, 380, 381)   # challenge/error in the run
    assert not portal_completo(True, 120, 381)    # shrank to < 50% → partial load, deactivate nothing


def test_snapshot_anterior_pega_o_dia_mais_recente_antes(tmp_path):
    for dia, n in (("2026-12-08", 1), ("2026-12-09", 2)):
        (tmp_path / dia).mkdir()
        (tmp_path / dia / "terrenos.json").write_text(json.dumps({"n": n}), encoding="utf-8")
    hoje = tmp_path / "2026-12-10"
    hoje.mkdir()
    assert snapshot_anterior(hoje / "terrenos.json") == {"n": 2}
    assert snapshot_anterior(tmp_path / "2026-12-08" / "terrenos.json") is None


# ───────── collection loop (fake browser, no network) ─────────
from src.scrapers.portais.coleta import Busca, rodar_busca
from src.scrapers.portais.navegador import PortalBloqueado


class _NavFalso:
    """Serves pages from a dict {page: ids or an exception}."""

    def __init__(self, paginas):
        self.paginas = paginas
        self.abertas = 0

    def abrir(self, url):
        self.abertas += 1
        pag = int(url.rsplit("=", 1)[1])
        conteudo = self.paginas.get(pag, [])
        if isinstance(conteudo, Exception):
            raise conteudo
        return ",".join(conteudo)


def _busca(total):
    parser = lambda h: ([{"id": i} for i in h.split(",") if i], total)
    return Busca("olx", "teste", lambda p: f"x?o={p}", parser, 2, 100)


def test_para_depois_de_paginas_so_com_destaques_repetidos():
    destaques = ["d1", "d2"]
    paginas = {1: ["a", "b"], 2: ["c", "d"], **{p: destaques for p in range(3, 60)}}
    nav = _NavFalso(paginas)
    res, novos = rodar_busca(nav, _busca(total=200), set(), None)
    # page 3 brings d1/d2 (new), pages 4-6 repeat them → stop; not 57 useless pages
    assert nav.abertas == 6
    assert [r["id"] for r in novos] == ["a", "b", "c", "d", "d1", "d2"]
    assert res.completo and not res.bloqueado


def test_olx_nao_para_no_total_dividido_por_pagina():
    # total=60 with 2 per page would mean 30 pages; OLX pages show fewer than announced,
    # so with confia_total=False it keeps going until pages stop bringing new ads.
    paginas = {p: [f"a{p}"] for p in range(1, 41)}
    nav = _NavFalso(paginas)
    b = Busca("olx", "t", lambda p: f"x?o={p}", lambda h: ([{"id": i} for i in h.split(",") if i], 60),
              2, 100, confia_total=False)
    res, novos = rodar_busca(nav, b, set(), None)
    assert len(novos) == 40 and res.completo  # page 41 is empty → ran out by itself


def test_olx_no_teto_de_paginas_ainda_com_novos_nao_e_completo():
    nav = _NavFalso({p: [f"a{p}"] for p in range(1, 200)})
    b = Busca("olx", "t", lambda p: f"x?o={p}", lambda h: ([{"id": i} for i in h.split(",") if i], 999),
              2, 100, confia_total=False)
    res, _ = rodar_busca(nav, b, set(), None)
    assert nav.abertas == 100 and not res.completo and "teto" in res.motivo


def test_so_primeira_pagina_le_uma_e_nunca_conta_como_completa():
    nav = _NavFalso({1: ["a", "b"], 2: ["c"]})
    b = Busca("zap", "teste", lambda p: f"x?o={p}", lambda h: ([{"id": i} for i in h.split(",") if i], 381),
              30, 1, so_primeira=True)
    res, novos = rodar_busca(nav, b, set(), None)
    assert nav.abertas == 1 and [r["id"] for r in novos] == ["a", "b"]
    assert not res.completo and not res.bloqueado  # partial by design: deactivates nothing


def test_buscas_de_terreno_tem_olx_completa_e_zap_imovelweb_so_pagina_1():
    from src.scrapers.portais.coleta import buscas
    t = {b.fonte: b for b in buscas("terrenos")}
    assert set(t) == {"olx", "zap", "imovelweb"}
    assert not t["olx"].so_primeira and t["zap"].so_primeira and t["imovelweb"].so_primeira
    assert t["imovelweb"].url(1).endswith("terrenos-venda-joao-pessoa-pb.html")


def test_bloqueio_guarda_o_que_ja_leu_e_nao_conta_como_completo():
    nav = _NavFalso({1: ["a", "b"], 2: PortalBloqueado("Um momento… (HTTP 403)")})
    res, novos = rodar_busca(nav, _busca(total=60), set(), None)
    assert [r["id"] for r in novos] == ["a", "b"]
    assert res.bloqueado and not res.completo


def test_portal_with_zero_land_listings_never_deactivates():
    assert not portal_completo(True, 0, None)  # e.g. OLX renamed the category: 0 land items, normal total


def test_linha_de_base_skips_incomplete_and_empty_days(tmp_path):
    import json

    from src.scrapers.portais.parse import TIPO_TERRENO
    def dia(nome, completo, n):
        d = tmp_path / nome
        d.mkdir()
        itens = [{"id": str(i), "type": TIPO_TERRENO, "url": "u"} for i in range(n)]
        (d / "terrenos.json").write_text(json.dumps({"portais": {"olx": {"completo": completo, "itens": itens}}}))
        return d
    dia("2026-12-08", True, 400)
    dia("2026-12-09", False, 50)   # broken day
    dia("2026-12-10", True, 0)     # empty day
    hoje = dia("2026-12-11", True, 10)
    assert linha_de_base(hoje / "terrenos.json", "olx") == 400
    assert linha_de_base(hoje / "terrenos.json", "zap") is None


def test_empty_page_is_read_again_before_it_counts_as_the_end():
    class _NavLento(_NavFalso):
        def abrir(self, url):
            pag = int(url.rsplit("=", 1)[1])
            if pag == 2 and not getattr(self, "ja", False):
                self.ja = True
                self.abertas += 1
                return ""  # slow render: empty the first time
            return super().abrir(url)
    nav = _NavLento({1: ["a"], 2: ["b"], 3: ["c"]})
    res, novos = rodar_busca(nav, _busca(total=None), set(), None)
    assert [r["id"] for r in novos] == ["a", "b", "c"] and res.completo


def test_id_repeated_within_a_page_is_kept_once():
    nav = _NavFalso({1: ["a", "a", "b"]})
    _, novos = rodar_busca(nav, _busca(total=None), set(), None)
    assert [r["id"] for r in novos] == ["a", "b"]

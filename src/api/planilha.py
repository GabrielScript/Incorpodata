"""Excel (.xlsx) export of the lot sheet and of the landbank (openpyxl, pure Python).

Same numbers and premises as the PDF (src/api/pdf.py), but as real numeric cells so the
analyst can keep working on them. Text that starts like a formula (=, +, -, @) is forced to a
text cell: addresses and landbank notes come from outside and must never run in Excel.
"""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from pydantic import BaseModel, Field, field_validator

from src.api.schemas import LotFicha

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
BRL = '"R$" #,##0'
M2 = '#,##0 "m²"'
METROS = '#,##0 "m"'
PCT = "0.0%"
NUM = "#,##0.0"

ESTAGIOS = {
    "triagem": "Triagem",
    "analise": "Análise",
    "opcao": "Opção",
    "due_diligence": "Due diligence",
    "adquirido": "Adquirido",
    "descartado": "Descartado",
}

_ACCENT = "0F5E57"
_TITULO = Font(name="Calibri", size=14, bold=True, color=_ACCENT)
_SECAO = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_SECAO_FUNDO = PatternFill("solid", fgColor=_ACCENT)
_CAB = Font(bold=True)
_CAB_FUNDO = PatternFill("solid", fgColor="E8EEEC")
_NOTA = Font(italic=True, color="5B6770", size=9)
_RODAPE = (
    "IncorpoData · viabilidade de terrenos · João Pessoa/PB. VGV e valor residual preliminares "
    "(método involutivo), às premissas indicadas. Não substitui projeto nem avaliação."
)

Linha = tuple[str, Any, str | None]  # label, value, number format


NOTAS_MAX = 4000


class ItemLandbank(BaseModel):
    """One saved lot as the browser keeps it (frontend/src/api/client.ts)."""
    lote_id: int
    estagio: str = Field("triagem", max_length=40)
    notas: str | None = None

    @field_validator("notas")
    @classmethod
    def _corta_notas(cls, v: str | None) -> str | None:
        # Cut, not reject: one long note must not block the whole landbank export.
        return v[:NOTAS_MAX] if v is not None else None


def _escreve(ws: Worksheet, linha: int, coluna: int, valor: Any, formato: str | None = None) -> None:
    if isinstance(valor, Decimal):  # numeric columns come back as Decimal from psycopg2
        valor = float(valor)
    celula = ws.cell(row=linha, column=coluna, value=valor)
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@"):
        celula.data_type = "s"  # never a formula
    if formato and isinstance(valor, (int, float)):
        celula.number_format = formato


def _secao(ws: Worksheet, linha: int, titulo: str) -> int:
    for col in (1, 2):
        ws.cell(row=linha, column=col).fill = _SECAO_FUNDO
    ws.cell(row=linha, column=1, value=titulo).font = _SECAO
    return linha + 1


def _bloco(ws: Worksheet, linha: int, titulo: str, linhas: list[Linha], nota: str | None = None) -> int:
    linha = _secao(ws, linha, titulo)
    for rotulo, valor, formato in linhas:
        _escreve(ws, linha, 1, rotulo)
        _escreve(ws, linha, 2, valor, formato)
        linha += 1
    if nota:
        _escreve(ws, linha, 1, f"Premissas: {nota}")
        ws.cell(row=linha, column=1).font = _NOTA
        linha += 1
    return linha + 1


def _bytes(wb: Workbook) -> bytes:
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _linhas_identificacao(f: LotFicha) -> list[Linha]:
    vb = f.viability
    return [
        ("Lote", f.id, None),
        ("Endereço", f.logradouro, None),
        ("Bairro", f.bairro, None),
        ("Inscrição cadastral", f.inscricao, None),
        ("Área (geometria)", f.area_geom_m2, M2),
        ("Área (cadastro)", f.area_cad_m2, M2),
        ("Zona", (vb.sigla if vb else None), None),
    ]


def _linhas_vgv(f: LotFicha) -> list[Linha]:
    v = f.vgv
    if v is None:
        return []
    return [
        ("VGV total", v.vgv_total, BRL),
        ("VGV por pavimento", v.vgv_por_pavimento, BRL),
        ("Pavimentos (premissa)", v.pavimentos, None),
        ("R$/m² de venda", v.preco_m2_venda, BRL),
        ("Comparáveis usados", v.n_comps, None),
        ("Área privativa total", v.area_privativa_total_m2, M2),
        ("Eficiência", v.eficiencia, PCT),
    ]


def _linhas_residual(f: LotFicha) -> list[Linha]:
    r = f.residual
    if r is None:
        return []
    linhas: list[Linha] = [
        ("Quanto pagar (valor residual)", r.residual_total, BRL),
        ("Residual por pavimento", r.residual_por_pavimento, BRL),
        ("Terreno / VGV", r.terreno_pct_vgv, PCT),
        ("Margem-alvo", r.margem_alvo, PCT),
        ("Custo de obra (R$/m²)", r.custo_obra_m2, BRL),
        ("Custos indiretos (% do VGV)", r.custos_indiretos_pct, PCT),
    ]
    if r.preco_pedido is not None:
        linhas.append(("Preço pedido (anúncio)", r.preco_pedido, BRL))
    return linhas


def _linhas_fluxo(f: LotFicha) -> list[Linha]:
    fx = f.fluxo
    if fx is None:
        return []
    return [
        ("TIR anual", fx.tir_anual, PCT),
        ("TMA anual", fx.tma_anual, PCT),
        ("VPL à TMA", fx.vpl, BRL),
        ("Exposição máxima de caixa", fx.exposicao_maxima, BRL),
        ("Mês da exposição máxima", fx.mes_exposicao_maxima, None),
        ("Payback (mês)", fx.payback_mes, None),
        ("Lucro", fx.lucro, BRL),
        ("Margem líquida", fx.margem_liquida, PCT),
        ("Terreno no fluxo", fx.custo_terreno, BRL),
    ]


def build_ficha_xlsx(ficha: LotFicha) -> bytes:
    """Workbook with the "Ficha" sheet and, when there is a cash flow, "Fluxo mensal"."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Ficha"
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 44
    ws.cell(row=1, column=1, value="IncorpoData · ficha do lote").font = _TITULO
    linha = 3
    linha = _bloco(ws, linha, "Lote", _linhas_identificacao(ficha))
    if ficha.alertas:
        linha = _bloco(ws, linha, "Conferir antes de seguir", [(a, None, None) for a in ficha.alertas])
    if ficha.vgv is not None:
        linha = _bloco(ws, linha, "VGV potencial", _linhas_vgv(ficha), ficha.vgv.premissas)
    if ficha.residual is not None:
        linha = _bloco(ws, linha, "Quanto pagar", _linhas_residual(ficha), ficha.residual.premissas)
    if ficha.fluxo is not None:
        linha = _bloco(ws, linha, "Retorno no tempo", _linhas_fluxo(ficha), ficha.fluxo.premissas)
    linha = _bloco(ws, linha, "Altura e zona", [
        ("Altura permitida", ficha.restricao.altura_label, None),
        ("Pavimentos máximos (orla)", ficha.restricao.pavimentos_max, None),
        ("Centro histórico (IPHAEP)", "sim" if ficha.restricao.em_centro_historico else "não", None),
    ])
    _escreve(ws, linha, 1, _RODAPE)
    ws.cell(row=linha, column=1).font = _NOTA
    for row in ws.iter_rows(min_col=1, max_col=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=c.column == 1 and len(str(c.value or "")) > 40)

    if ficha.fluxo is not None and ficha.fluxo.meses:
        wf = wb.create_sheet("Fluxo mensal")
        cab = ("Mês", "Receita", "Custos", "Fluxo", "Acumulado")
        for col, titulo in enumerate(cab, start=1):
            c = wf.cell(row=1, column=col, value=titulo)
            c.font, c.fill = _CAB, _CAB_FUNDO
            wf.column_dimensions[c.column_letter].width = 8 if col == 1 else 18
        for i, m in enumerate(ficha.fluxo.meses, start=2):
            _escreve(wf, i, 1, m.mes)
            for col, v in enumerate((m.receita, m.custos, m.fluxo, m.acumulado), start=2):
                _escreve(wf, i, col, v, BRL)
        wf.freeze_panes = "A2"
    return _bytes(wb)


_COLUNAS_LANDBANK: list[tuple[str, str | None, str | None, int]] = [
    # header, key in the score row, number format, width
    ("Lote", None, None, 10),
    ("Endereço", "logradouro", None, 34),
    ("Bairro", "bairro", None, 20),
    ("Estágio", None, None, 14),
    ("Notas", None, None, 40),
    ("Área", "area_m2", M2, 12),
    ("Zona", "sigla", None, 8),
    ("VGV total", "vgv_total", BRL, 16),
    ("Quanto pagar (residual)", "residual_total", BRL, 20),
    ("Terreno / VGV", "terreno_pct_vgv", PCT, 12),
    ("IncorpoScore", "score_total", NUM, 12),
    ("Distância ao mar", "dist_orla_m", METROS, 14),
]


def build_landbank_xlsx(itens: list[ItemLandbank], numeros: dict[int, dict[str, Any]]) -> bytes:
    """One row per saved lot, in the given order; numbers from geo.lote_score at default premises.

    A lot missing from `numeros` (no longer a candidate) keeps its row with blank numbers.
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "Landbank"
    for col, (titulo, _, _, largura) in enumerate(_COLUNAS_LANDBANK, start=1):
        c = ws.cell(row=1, column=col, value=titulo)
        c.font, c.fill = _CAB, _CAB_FUNDO
        ws.column_dimensions[c.column_letter].width = largura
    for i, item in enumerate(itens, start=2):
        n = numeros.get(item.lote_id, {})
        proprios = {
            "Lote": item.lote_id,
            "Estágio": ESTAGIOS.get(item.estagio, item.estagio),
            "Notas": item.notas,
        }
        for col, (titulo, chave, formato, _) in enumerate(_COLUNAS_LANDBANK, start=1):
            valor = proprios[titulo] if chave is None else n.get(chave)
            _escreve(ws, i, col, valor, formato)
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions
    sobre = wb.create_sheet("Sobre")
    sobre.column_dimensions["A"].width = 100
    sobre.cell(row=1, column=1, value="IncorpoData · landbank").font = _TITULO
    _escreve(sobre, 3, 1, "Números às premissas padrão do IncorpoData (custo de obra CUB-PB, margem 20%). "
                          "Para outras premissas, exporte a ficha de cada lote.")
    _escreve(sobre, 4, 1, _RODAPE)
    return _bytes(wb)

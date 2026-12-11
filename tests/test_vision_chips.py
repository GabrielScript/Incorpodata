from shapely.geometry import Polygon, box

from src.vision.chips import CHIP_PX, LADO_MAX_M, LADO_MIN_M, MARGEM, janela_do_lote, mascara_lote


def test_janela_centrada_com_margem():
    lote = box(1000, 2000, 1050, 2020)  # 50 × 20 m
    jan = janela_do_lote(lote)
    assert jan.lado == 50 * MARGEM
    assert (jan.minx + jan.maxx) / 2 == 1025
    assert (jan.miny + jan.maxy) / 2 == 2010


def test_janela_respeita_lado_minimo_e_maximo():
    assert janela_do_lote(box(0, 0, 5, 5)).lado == LADO_MIN_M
    assert janela_do_lote(box(0, 0, 2000, 900)).lado == LADO_MAX_M


def test_gleba_em_l_centra_no_ponto_interno():
    # "L" gigante: centro do envelope (1000, 1000) cai fora do polígono.
    gleba = Polygon([(0, 0), (2000, 0), (2000, 300), (300, 300), (300, 2000), (0, 2000)])
    jan = janela_do_lote(gleba)
    centro = ((jan.minx + jan.maxx) / 2, (jan.miny + jan.maxy) / 2)
    assert gleba.contains(Polygon.from_bounds(centro[0] - 1, centro[1] - 1, centro[0] + 1, centro[1] + 1))


def test_mascara_cobre_fracao_esperada_e_norte_em_cima():
    lote = box(0, 0, 50, 50)
    jan = janela_do_lote(lote)  # lado 70: lote ocupa (50/70)² ≈ 51%
    m = mascara_lote(lote, jan)
    assert m.shape == (CHIP_PX, CHIP_PX)
    assert abs(m.mean() - (50 / 70) ** 2) < 0.02

    # Metade norte do lote → pixels na metade de cima do chip.
    norte = box(0, 25, 50, 50)
    mn = mascara_lote(norte, jan)
    assert mn[: CHIP_PX // 2].sum() > 0 and mn[CHIP_PX // 2 + 5 :].sum() == 0


def test_mascara_respeita_furo():
    anel = Polygon(box(0, 0, 40, 40).exterior.coords, [box(10, 10, 30, 30).exterior.coords])
    jan = janela_do_lote(anel)
    cheio = mascara_lote(box(0, 0, 40, 40), jan).sum()
    assert mascara_lote(anel, jan).sum() < cheio * 0.8

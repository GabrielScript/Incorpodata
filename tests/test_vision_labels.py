import math

import pandas as pd
import torch

from src.vision.embed import _media_ponderada
from src.vision.labels import rotular


def test_rotulo_so_onde_cadastro_e_footprint_concordam():
    tipo = pd.Series(["TERRITORIAL", "TERRITORIAL", "TERRITORIAL", "PREDIAL", "PREDIAL"])
    pct = pd.Series([0.0, 10.0, 50.0, 0.0, 60.0])
    r = rotular(tipo, pct).tolist()
    assert r[0] == 1.0            # vago nas duas fontes
    assert math.isnan(r[1])       # edificação parcial: ambíguo
    assert r[2] == 0.0            # IPTU atrasado: footprint manda
    assert math.isnan(r[3])       # PREDIAL sem footprint: demolido ou lacuna — fora do treino
    assert r[4] == 0.0


def test_media_ponderada_isola_tokens_do_lote():
    tokens = torch.tensor([[[1.0, 0.0], [0.0, 1.0], [0.0, 1.0]]])  # (1, 3, 2)
    dentro = _media_ponderada(tokens, torch.tensor([[1.0, 0.0, 0.0]]))
    assert torch.allclose(dentro, torch.tensor([[1.0, 0.0]]))
    # Peso todo zero (lote fora do chip) cai na média simples em vez de NaN.
    vazio = _media_ponderada(tokens, torch.zeros(1, 3))
    assert torch.allclose(vazio, tokens.mean(1))


def test_sam3_nome_do_roboflow_e_rasterizacao():
    from src.vision.sam3 import lote_do_arquivo, rasterizar

    assert lote_do_arquivo("lote_305676_jpg.rf.9f8e7d.jpg") == 305676
    assert lote_do_arquivo("outra.jpg") is None
    # Quadrado cobrindo o quadrante superior-esquerdo de uma imagem 512 → 1/4 do chip 256.
    m = rasterizar([[0, 0, 256, 0, 256, 256, 0, 256]], 512, 512)
    assert abs(m.mean() - 0.25) < 0.01

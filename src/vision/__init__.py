"""Experimento de visão computacional: ocupação real do lote a partir da ortofoto 2021.

Offline e isolado do app: chips → embeddings DINOv3 → p(vago) → precificação por VGV.
Nada aqui roda no Cloud Run (sem GPU); resultados vão p/ data/vision/ e o banco local.
No Kaggle, INCORPODATA_VISAO_DIR aponta p/ um diretório gravável (/kaggle/working/...).
"""
import os
from pathlib import Path

DIR_VISAO = Path(os.getenv("INCORPODATA_VISAO_DIR", "data/vision"))

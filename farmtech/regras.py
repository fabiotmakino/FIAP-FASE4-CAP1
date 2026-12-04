"""Regras de domínio: classes de umidade e a regra fixa de irrigação da Fase 2.

Ajuste REGRA_FASE2 para refletir exatamente a lógica que o grupo embarcou
no ESP32 na Fase 2 — ela é a linha de base contra a qual o modelo é comparado.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Faixas de umidade do solo (%) usadas como rótulo do modelo
LIMIAR_SECA = 40.0       # abaixo disso: SECA (estresse hídrico)
LIMIAR_UMIDA = 70.0      # acima disso: UMIDA
CLASSES = ["SECA", "MODERADA", "UMIDA"]

HORIZONTE_H = 3          # o modelo olha 3 horas à frente

# Regra fixa da Fase 2 (ESP32): liga a bomba quando o solo está seco, o pH
# está na faixa aceitável e há presença de fósforo OU potássio.
REGRA_FASE2 = {
    "umidade_max": 40.0,
    "ph_min": 5.5,
    "ph_max": 7.5,
    "fosforo_min": 10.0,     # mg/dm3 — equivale ao "botão P pressionado"
    "potassio_min": 60.0,    # mg/dm3 — equivale ao "botão K pressionado"
}


def classe_umidade(u):
    """Converte umidade (%) em SECA / MODERADA / UMIDA. Aceita escalar ou Series."""
    if isinstance(u, (pd.Series, np.ndarray)):
        u = pd.Series(u)
        return pd.Series(np.select([u < LIMIAR_SECA, u > LIMIAR_UMIDA], ["SECA", "UMIDA"], "MODERADA"),
                         index=u.index).where(u.notna())
    if u is None or (isinstance(u, float) and np.isnan(u)):
        return None
    return "SECA" if u < LIMIAR_SECA else ("UMIDA" if u > LIMIAR_UMIDA else "MODERADA")


def regra_fase2(umidade, ph, fosforo, potassio):
    """True = a regra fixa da Fase 2 ligaria a bomba. Vetorizada."""
    r = REGRA_FASE2
    return ((umidade < r["umidade_max"]) & (ph >= r["ph_min"]) & (ph <= r["ph_max"])
            & ((fosforo >= r["fosforo_min"]) | (potassio >= r["potassio_min"])))

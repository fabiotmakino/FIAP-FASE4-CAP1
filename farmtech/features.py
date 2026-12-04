"""Preparação do conjunto de treino a partir do histórico (Fase 3).

Usada tanto no treino (ml/treinar_modelo.py) quanto no painel, garantindo
que as previsões on-line recebam exatamente os mesmos atributos do treino.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .regras import HORIZONTE_H, LIMIAR_SECA, classe_umidade

# Faixas fisicamente plausíveis (espelham TIPO_SENSOR no banco)
FAIXAS_PADRAO = {"umidade": (0, 100), "ph": (0, 14), "fosforo": (0, 200), "potassio": (0, 600)}

ATRIBUTOS_CANDIDATOS = ["umidade", "delta_umid_1h", "delta_umid_3h", "hora_sin", "hora_cos",
                        "ph", "fosforo", "potassio", "bomba_ligada_ant"]
# Atributos mantidos por razão de domínio, mesmo com correlação baixa.
OBRIGATORIOS = ["umidade"]
# Pares que só fazem sentido juntos (codificação cíclica da hora)
PARES = [("hora_sin", "hora_cos")]

ALVO_CLASSIFICACAO = "precisa_irrigar"   # 1 = solo seco agora ou nas próximas H horas
ALVO_REGRESSAO = "umidade_futura"        # umidade (%) daqui a H horas


def limpar(ciclos: pd.DataFrame, faixas: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Trata valores fora de faixa e ausentes. Retorna (df, relatório de limpeza)."""
    faixas = {**FAIXAS_PADRAO, **{k.lower(): v for k, v in (faixas or {}).items()}}
    df = ciclos.copy()
    rel = {"ciclos": len(df)}
    for col, (lo, hi) in faixas.items():
        if col not in df:
            continue
        fora = (df[col] < lo) | (df[col] > hi)
        rel[f"fora_faixa_{col}"] = int(fora.sum())
        df.loc[fora, col] = np.nan
        rel[f"ausentes_{col}"] = int(df[col].isna().sum())

    partes = []
    for _, g in df.groupby("id_talhao", sort=False):
        g = g.set_index("data_hora").sort_index()
        # Garante grade horária contínua (ciclos perdidos viram NaN)
        g = g.reindex(pd.date_range(g.index.min(), g.index.max(), freq="h"))
        g.index.name = "data_hora"
        g[["id_talhao", "talhao"]] = g[["id_talhao", "talhao"]].ffill().bfill()
        g["bomba_ligada"] = g["bomba_ligada"].fillna(0)
        # Umidade e pH: interpolação temporal curta (até 3 ciclos)
        g["umidade"] = g["umidade"].interpolate(limit=3, limit_area="inside")
        g["ph"] = g["ph"].interpolate(limit=3, limit_area="inside")
        # Nutrientes variam devagar: carrega o último valor válido por até 24 ciclos
        g[["fosforo", "potassio"]] = g[["fosforo", "potassio"]].ffill(limit=24)
        partes.append(g.reset_index())
    out = pd.concat(partes, ignore_index=True)
    out["id_talhao"] = out["id_talhao"].astype(int)
    rel["ausentes_restantes_umidade"] = int(out["umidade"].isna().sum())
    return out, rel


def montar_atributos(df: pd.DataFrame, com_alvo: bool = True) -> pd.DataFrame:
    """Cria atributos derivados e, opcionalmente, o alvo no horizonte."""
    partes = []
    for _, g in df.groupby("id_talhao", sort=False):
        g = g.sort_values("data_hora").copy()
        g["delta_umid_1h"] = g["umidade"].diff(1)
        g["delta_umid_3h"] = g["umidade"].diff(3)
        hora = g["data_hora"].dt.hour
        g["hora_sin"] = np.sin(2 * np.pi * hora / 24)
        g["hora_cos"] = np.cos(2 * np.pi * hora / 24)
        g["bomba_ligada_ant"] = g["bomba_ligada"].shift(1).fillna(0)
        # Horas de bomba ligada no horizonte [t, t+H): usado só no regressor ("e se eu não irrigar?")
        g["irrigacao_prox_h"] = (g["bomba_ligada"][::-1].rolling(HORIZONTE_H, min_periods=1).sum()[::-1])
        if com_alvo:
            g["umidade_futura"] = g["umidade"].shift(-HORIZONTE_H)
            g["classe_atual"] = classe_umidade(g["umidade"])
            g["classe_futura"] = classe_umidade(g["umidade_futura"])
            # Necessidade de irrigação observável em todo o histórico: o solo está seco
            # agora ou fica seco em algum ciclo até t+H. (Se a bomba ligou dentro da
            # janela, foi justamente porque a umidade caiu abaixo do limiar.)
            janela = pd.concat([g["umidade"].shift(-k) for k in range(HORIZONTE_H + 1)], axis=1)
            minimo = janela.min(axis=1, skipna=False)
            g["umidade_min_janela"] = minimo
            g["precisa_irrigar"] = (minimo < LIMIAR_SECA).astype(float).where(minimo.notna())
        partes.append(g)
    return pd.concat(partes, ignore_index=True)


def matriz_correlacao(df: pd.DataFrame) -> pd.DataFrame:
    return df[ATRIBUTOS_CANDIDATOS + [ALVO_CLASSIFICACAO, ALVO_REGRESSAO]].corr(numeric_only=True)


def selecionar_atributos(corr_alvo: pd.Series, limiar: float = 0.12) -> list[str]:
    """Mantém |r| >= limiar com o alvo, os obrigatórios e os pares completos."""
    escolhidos = {c for c in ATRIBUTOS_CANDIDATOS if abs(corr_alvo.get(c, 0)) >= limiar or c in OBRIGATORIOS}
    for a, b in PARES:
        if a in escolhidos or b in escolhidos:
            escolhidos |= {a, b}
    return [c for c in ATRIBUTOS_CANDIDATOS if c in escolhidos]


def ultimo_estado_por_talhao(ciclos: pd.DataFrame, faixas=None) -> pd.DataFrame:
    """Última linha válida de cada talhão, pronta para previsão (irrigação planejada = 0)."""
    limpo, _ = limpar(ciclos, faixas)
    feats = montar_atributos(limpo, com_alvo=False)
    feats = feats.dropna(subset=["umidade", "delta_umid_1h", "delta_umid_3h"])
    return feats.sort_values("data_hora").groupby("id_talhao").tail(1).reset_index(drop=True)

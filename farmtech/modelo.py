"""Carga segura dos modelos e geração de previsões/recomendações."""
from __future__ import annotations

from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from . import config, features, integridade, repositorio
from .regras import HORIZONTE_H, classe_umidade, regra_fase2


class ModeloAdulterado(RuntimeError):
    pass


def carregar() -> dict:
    """Carrega classificador e regressor conferindo o SHA-256 registrado em MODELO_ML.

    Um .joblib executa código ao ser desserializado; por isso o arquivo só é
    carregado se o hash bater com o registrado no treino.
    """
    out = {}
    for tarefa, arq in (("CLASSIFICACAO", config.ARQUIVO_CLASSIFICADOR), ("REGRESSAO", config.ARQUIVO_REGRESSOR)):
        reg = repositorio.modelo_mais_recente(tarefa)
        if reg is None or not arq.exists():
            raise FileNotFoundError("Modelo não treinado. Rode: python ml/treinar_modelo.py")
        if integridade.sha256_arquivo(arq) != reg["hash_arquivo"]:
            raise ModeloAdulterado(f"Hash de {arq.name} difere do registrado em MODELO_ML (id {reg['id_modelo']}).")
        out[tarefa] = {**joblib.load(arq), "registro": reg}
    return out


def prever(modelos: dict, estado: pd.DataFrame) -> pd.DataFrame:
    """Recebe linhas com atributos montados e devolve probabilidade, umidade prevista e recomendação."""
    clf, reg = modelos["CLASSIFICACAO"], modelos["REGRESSAO"]
    x = estado.copy()
    x["irrigacao_prox_h"] = 0          # cenário avaliado: "e se eu NÃO irrigar?"
    prob = clf["pipeline"].predict_proba(x[clf["atributos"]])[:, 1]
    umid = reg["pipeline"].predict(x[reg["atributos"]])
    x["prob_seca"] = np.round(prob, 4)
    x["umidade_prevista"] = np.round(np.clip(umid, 0, 100), 2)
    x["classe_prevista"] = classe_umidade(pd.Series(x["umidade_prevista"].values, index=x.index))
    x["recomendacao"] = np.where(prob >= clf["limiar_decisao"], "IRRIGAR", "NAO_IRRIGAR")
    liga_regra = regra_fase2(x["umidade"], x["ph"], x["fosforo"], x["potassio"])   # NaN -> False
    x["decisao_regra_fase2"] = np.where(liga_regra, "IRRIGAR", "NAO_IRRIGAR")
    return x


def gravar_previsoes(modelos: dict, prev: pd.DataFrame, con, com_realizado: pd.DataFrame | None = None) -> int:
    """Persiste as previsões (com selo HMAC). Se `com_realizado` vier, confere o acerto."""
    id_modelo = modelos["CLASSIFICACAO"]["registro"]["id_modelo"]
    agora = datetime.now().replace(microsecond=0)
    n = 0
    for r in prev.itertuples():
        classe_real = acertou = None
        if com_realizado is not None and getattr(r, "precisa_irrigar", None) is not None \
                and not pd.isna(r.precisa_irrigar):
            classe_real = classe_umidade(float(r.umidade_futura)) if not pd.isna(r.umidade_futura) else None
            acertou = "S" if (r.recomendacao == "IRRIGAR") == bool(r.precisa_irrigar) else "N"
        repositorio.salvar_previsao(
            con, id_talhao=int(r.id_talhao), id_modelo=int(id_modelo), data_hora_referencia=r.data_hora,
            horizonte_h=HORIZONTE_H, classe_prevista=r.classe_prevista, prob_seca=float(r.prob_seca),
            umidade_prevista=float(r.umidade_prevista), recomendacao=r.recomendacao,
            decisao_regra_fase2=r.decisao_regra_fase2, classe_real=classe_real, acertou=acertou,
            data_hora_geracao=agora)
        n += 1
    return n


def estado_atual() -> pd.DataFrame:
    """Último ciclo de cada talhão (usa só as últimas 48 h de leituras)."""
    from datetime import timedelta
    from sqlalchemy import func, select
    from .db import engine, leitura
    with engine().connect() as c:
        ultimo = c.execute(select(func.max(leitura.c.data_hora))).scalar()
    if ultimo is None:
        return pd.DataFrame()
    ciclos = repositorio.carregar_ciclos(inicio=pd.Timestamp(ultimo).to_pydatetime() - timedelta(hours=48))
    return features.ultimo_estado_por_talhao(ciclos, repositorio.faixas_sensores())

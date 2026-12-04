"""Gera previsões retroativas no período de teste e confere o acerto de cada recomendação.

Simula o uso do modelo em produção: a cada dia, às 06h, 12h e 18h, o modelo
olha as leituras do momento e recomenda irrigar ou não. Como o futuro já é
conhecido no histórico, cada previsão é conferida (PREVISAO.ACERTOU), o que
alimenta a "taxa de acerto das recomendações" no painel.

Uso:  python -m scripts.gerar_previsoes [--horas 6,12,18]
"""
from __future__ import annotations

import argparse

import pandas as pd

from farmtech import auditoria, features, modelo, repositorio
from farmtech.db import engine


def main(horas=(6, 12, 18)) -> None:
    modelos = modelo.carregar()
    inicio_teste = pd.Timestamp(modelos["CLASSIFICACAO"]["treino_ate"])
    ciclos = repositorio.carregar_ciclos()
    limpo, _ = features.limpar(ciclos, repositorio.faixas_sensores())
    dados = features.montar_atributos(limpo)
    alvo = dados[(dados["data_hora"] >= inicio_teste) & dados["data_hora"].dt.hour.isin(horas)]
    alvo = alvo.dropna(subset=["umidade", "delta_umid_3h"])
    prev = modelo.prever(modelos, alvo)
    with engine().begin() as con:
        n = modelo.gravar_previsoes(modelos, prev, con, com_realizado=prev)
        auditoria.registrar("PREVISOES_GERADAS", f"{n} previsões retroativas a partir de {inicio_teste}", con=con)
    taxa = (prev["recomendacao"].eq("IRRIGAR") == prev["precisa_irrigar"].astype(bool)).mean()
    print(f"{n} previsões gravadas. Taxa de acerto das recomendações: {taxa:.1%}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", default="6,12,18")
    main(tuple(int(h) for h in ap.parse_args().horas.split(",")))

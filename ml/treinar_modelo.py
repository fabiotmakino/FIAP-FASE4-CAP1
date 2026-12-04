"""Treino, avaliação e registro do modelo preditivo de irrigação — FarmTech Fase 4.

Pipeline:
 1. Consulta o histórico da Fase 3 no banco (LEITURA + ACIONAMENTO_IRRIGACAO).
 2. Trata valores ausentes e fora de faixa; cria atributos derivados.
 3. Análise de correlação -> seleção de atributos.
 4. CLASSIFICAÇÃO (principal): "precisa irrigar?" = solo seco agora ou nas
    próximas 3 h. Compara 4 algoritmos com validação cruzada temporal.
 5. REGRESSÃO (complementar): umidade daqui a 3 h se a bomba ficar desligada (RMSE).
 6. Teste em período posterior (holdout temporal) + comparação com a regra fixa da Fase 2.
 7. Salva os modelos (.joblib), figuras e métricas, e registra a versão em MODELO_ML.

Uso (na raiz do repositório):  python ml/treinar_modelo.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score,
                             mean_squared_error, precision_score, recall_score)
from sklearn.model_selection import TimeSeriesSplit, cross_validate
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import GradientBoostingClassifier
from sqlalchemy import func, select

from farmtech import config, features, integridade, repositorio
from farmtech.db import engine, leitura
from farmtech.regras import HORIZONTE_H, LIMIAR_SECA, REGRA_FASE2, regra_fase2

SEMENTE = 42
FRACAO_TESTE = 0.20
REL = config.DIR_RELATORIOS
REL.mkdir(parents=True, exist_ok=True)
config.DIR_MODELOS.mkdir(parents=True, exist_ok=True)

# Paleta (validada para daltonismo): talhões/séries e cores de estado
AZUL, LARANJA, AQUA, CINZA = "#257de0", "#f47230", "#00b894", "#8a8a8a"
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#bdbdbd", "axes.labelcolor": "#333", "xtick.color": "#555",
                     "ytick.color": "#555", "axes.titleweight": "bold", "figure.dpi": 110})


def pipeline(estimador, escalar=False) -> Pipeline:
    passos = [("imputar", SimpleImputer(strategy="median"))]
    if escalar:
        passos.append(("escalar", StandardScaler()))
    passos.append(("modelo", estimador))
    return Pipeline(passos)


def salvar_matriz(cm, rotulos, titulo, arquivo, cor="Blues"):
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    ax.imshow(cm, cmap=cor)
    for (i, j), v in np.ndenumerate(cm):
        ax.text(j, i, f"{v}", ha="center", va="center",
                color="white" if v > cm.max() * 0.6 else "#191919", fontsize=11)
    ax.set_xticks(range(len(rotulos)), rotulos)
    ax.set_yticks(range(len(rotulos)), rotulos)
    ax.set_xlabel("Decisão / previsão")
    ax.set_ylabel("Real")
    ax.set_title(titulo, fontsize=10)
    fig.tight_layout()
    fig.savefig(REL / arquivo)
    plt.close(fig)


def main() -> None:
    print("1) Carregando histórico do banco…")
    ciclos = repositorio.carregar_ciclos()
    with engine().connect() as c:
        status = dict(c.execute(select(leitura.c.status_qualidade, func.count())
                                .group_by(leitura.c.status_qualidade)).all())
    limpo, rel_limpeza = features.limpar(ciclos, repositorio.faixas_sensores())
    rel_limpeza["status_leituras"] = status
    dados = features.montar_atributos(limpo)

    print("2) Correlação e seleção de atributos…")
    corr = features.matriz_correlacao(dados)
    attrs_clf = features.selecionar_atributos(corr[features.ALVO_CLASSIFICACAO])
    attrs_reg = features.selecionar_atributos(corr[features.ALVO_REGRESSAO]) + ["irrigacao_prox_h"]
    print("   classificação:", attrs_clf)
    print("   regressão    :", attrs_reg)

    fig, ax = plt.subplots(figsize=(7.5, 6))
    rot = corr.columns.tolist()
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.set_xticks(range(len(rot)), rot, rotation=60, ha="right")
    ax.set_yticks(range(len(rot)), rot)
    for (i, j), v in np.ndenumerate(corr.values):
        ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=7,
                color="white" if abs(v) > 0.6 else "#191919")
    fig.colorbar(im, ax=ax, shrink=0.8, label="r de Pearson")
    ax.set_title("Correlação entre atributos e alvos")
    fig.tight_layout()
    fig.savefig(REL / "correlacao.png")
    plt.close(fig)

    # ------------------------------------------------------- conjunto
    base = dados.dropna(subset=["umidade", "delta_umid_3h", features.ALVO_CLASSIFICACAO,
                                features.ALVO_REGRESSAO]).sort_values("data_hora").reset_index(drop=True)
    corte = base["data_hora"].quantile(1 - FRACAO_TESTE)
    treino, teste = base[base["data_hora"] < corte], base[base["data_hora"] >= corte]
    print(f"   amostras: {len(base)} | treino até {corte:%d/%m/%Y %H:%M}: {len(treino)} | teste: {len(teste)}")
    y_tr = treino[features.ALVO_CLASSIFICACAO].astype(int)
    y_te = teste[features.ALVO_CLASSIFICACAO].astype(int)

    # ---------------------------------------------- 3) classificação + CV
    print("3) Validação cruzada temporal (5 dobras) — classificação…")
    tscv = TimeSeriesSplit(n_splits=5)
    candidatos = {
        "Baseline (classe majoritária)": pipeline(DummyClassifier(strategy="most_frequent")),
        "Regressão Logística": pipeline(LogisticRegression(max_iter=1000), escalar=True),
        "Árvore de Decisão": pipeline(DecisionTreeClassifier(max_depth=6, min_samples_leaf=20,
                                                             random_state=SEMENTE)),
        "Random Forest": pipeline(RandomForestClassifier(n_estimators=300, max_depth=10, min_samples_leaf=5,
                                                         n_jobs=-1, random_state=SEMENTE)),
        "Gradient Boosting": pipeline(GradientBoostingClassifier(random_state=SEMENTE)),
    }
    cv_res = {}
    for nome, pipe in candidatos.items():
        r = cross_validate(pipe, treino[attrs_clf], y_tr, cv=tscv,
                           scoring=["accuracy", "f1", "balanced_accuracy"])
        cv_res[nome] = {m: (float(r[f"test_{m}"].mean()), float(r[f"test_{m}"].std()))
                        for m in ("accuracy", "f1", "balanced_accuracy")}
        print(f"   {nome:32s} acc={cv_res[nome]['accuracy'][0]:.3f}±{cv_res[nome]['accuracy'][1]:.3f} "
              f"f1={cv_res[nome]['f1'][0]:.3f}")
    # Ablação: mesmos dados com TODOS os candidatos (inclui pH, P, K) para validar a seleção
    r = cross_validate(pipeline(RandomForestClassifier(n_estimators=300, max_depth=10, min_samples_leaf=5,
                                                       n_jobs=-1, random_state=SEMENTE)),
                       treino[features.ATRIBUTOS_CANDIDATOS], y_tr, cv=tscv, scoring=["accuracy", "f1"])
    ablacao = {"accuracy": float(r["test_accuracy"].mean()), "f1": float(r["test_f1"].mean())}

    reais = {k: v for k, v in cv_res.items() if not k.startswith("Baseline")}
    escolhido = max(reais, key=lambda k: (round(reais[k]["f1"][0], 3), reais[k]["accuracy"][0]))
    print(f"   -> escolhido: {escolhido}")
    clf = candidatos[escolhido].fit(treino[attrs_clf], y_tr)

    fig, ax = plt.subplots(figsize=(7, 3.4))
    nomes = list(cv_res)
    acc = [cv_res[n]["accuracy"][0] for n in nomes]
    f1s = [cv_res[n]["f1"][0] for n in nomes]
    yy = np.arange(len(nomes))
    ax.barh(yy - 0.2, acc, height=0.36, color=AZUL, label="Acurácia")
    ax.barh(yy + 0.2, f1s, height=0.36, color=LARANJA, label="F1 (classe 'irrigar')")
    for i in range(len(nomes)):
        ax.text(acc[i] + 0.01, yy[i] - 0.2, f"{acc[i]:.3f}", va="center", fontsize=8)
        ax.text(f1s[i] + 0.01, yy[i] + 0.2, f"{f1s[i]:.3f}", va="center", fontsize=8)
    ax.set_yticks(yy, nomes)
    ax.set_xlim(0, 1.1)
    ax.invert_yaxis()
    ax.legend(frameon=False, ncol=2, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    ax.set_title("Validação cruzada temporal (média de 5 dobras)", pad=24)
    fig.tight_layout()
    fig.savefig(REL / "cv_comparacao.png")
    plt.close(fig)

    # ------------------------------------------------ 4) teste + regra
    print("4) Teste no período final e comparação com a regra da Fase 2…")
    prob = clf.predict_proba(teste[attrs_clf])[:, 1]
    dec_modelo = (prob >= 0.5).astype(int)
    dec_regra = regra_fase2(teste["umidade"], teste["ph"], teste["fosforo"], teste["potassio"]).astype(int).values
    dec_so_umid = (teste["umidade"] < REGRA_FASE2["umidade_max"]).astype(int).values

    def metricas(pred):
        return {"acuracia": float(accuracy_score(y_te, pred)), "precisao": float(precision_score(y_te, pred)),
                "recall": float(recall_score(y_te, pred)), "f1": float(f1_score(y_te, pred)),
                "matriz_confusao": confusion_matrix(y_te, pred).tolist()}

    comparacao = {"Modelo (" + escolhido + ")": metricas(dec_modelo),
                  "Regra fixa da Fase 2": metricas(dec_regra),
                  "Só umidade < 40% (sem pH/P/K)": metricas(dec_so_umid)}
    for k, v in comparacao.items():
        print(f"   {k:38s} acc={v['acuracia']:.3f} recall={v['recall']:.3f} precisão={v['precisao']:.3f}")
    rot2 = ["Não irrigar", "Irrigar"]
    salvar_matriz(confusion_matrix(y_te, dec_modelo), rot2, f"Modelo — {escolhido}", "matriz_confusao_modelo.png")
    salvar_matriz(confusion_matrix(y_te, dec_regra), rot2, "Regra fixa da Fase 2", "matriz_confusao_regra.png",
                  cor="Oranges")

    # Onde cada um erra (para a discussão)
    t = teste.assign(modelo=dec_modelo, regra=dec_regra, real=y_te.values)
    erros_regra = t[(t.regra == 0) & (t.real == 1)]
    motivos = {
        "antecipacao (umidade >= 40% agora, < 40% em até 3 h)": int((erros_regra["umidade"] >= LIMIAR_SECA).sum()),
        "bloqueio por pH/P/K com solo seco": int((erros_regra["umidade"] < LIMIAR_SECA).sum()),
    }
    por_talhao = (t.groupby("talhao").apply(lambda g: pd.Series({
        "acuracia_modelo": accuracy_score(g.real, g.modelo), "acuracia_regra": accuracy_score(g.real, g.regra),
        "recall_modelo": recall_score(g.real, g.modelo, zero_division=0),
        "recall_regra": recall_score(g.real, g.regra, zero_division=0)}), include_groups=False).round(3))

    fig, ax = plt.subplots(figsize=(7, 3.2))
    mets = ["acuracia", "precisao", "recall", "f1"]
    largura = 0.26
    cores = [AZUL, LARANJA, AQUA]
    for i, (nome, v) in enumerate(comparacao.items()):
        xs = np.arange(len(mets)) + (i - 1) * largura
        ax.bar(xs, [v[m] for m in mets], width=largura - 0.02, color=cores[i], label=nome)
        for x, m in zip(xs, mets):
            ax.text(x, v[m] + 0.015, f"{v[m]:.2f}", ha="center", fontsize=7)
    ax.set_xticks(range(len(mets)), ["Acurácia", "Precisão", "Recall", "F1"])
    ax.set_ylim(0, 1.12)
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.18))
    ax.set_title("Decisão de irrigar no conjunto de teste", pad=26)
    fig.tight_layout()
    fig.savefig(REL / "comparacao_regra_fase2.png")
    plt.close(fig)

    # Importância (permutação seria mais robusta; RF/GB expõem a impureza)
    est = clf.named_steps["modelo"]
    importancias = None
    if hasattr(est, "feature_importances_"):
        importancias = dict(sorted(zip(attrs_clf, est.feature_importances_.round(4).tolist()),
                                   key=lambda kv: -kv[1]))
        fig, ax = plt.subplots(figsize=(6, 3))
        ks, vs = list(importancias)[::-1], list(importancias.values())[::-1]
        ax.barh(ks, vs, color=AZUL, height=0.6)
        for k, v in zip(ks, vs):
            ax.text(v + 0.005, k, f"{v:.2f}", va="center", fontsize=8)
        ax.set_title("Importância dos atributos (modelo escolhido)")
        fig.tight_layout()
        fig.savefig(REL / "importancia_atributos.png")
        plt.close(fig)

    # ---------------------------------------------- 5) regressão (RMSE)
    print("5) Regressão: umidade em 3 h (RMSE)…")
    yr_tr, yr_te = treino[features.ALVO_REGRESSAO], teste[features.ALVO_REGRESSAO]
    regs = {
        "Ridge": pipeline(Ridge(alpha=1.0), escalar=True),
        "Random Forest": pipeline(RandomForestRegressor(n_estimators=300, max_depth=12, min_samples_leaf=5,
                                                        n_jobs=-1, random_state=SEMENTE)),
        "HistGradientBoosting": pipeline(HistGradientBoostingRegressor(random_state=SEMENTE)),
    }
    cv_reg = {}
    for nome, pipe in regs.items():
        r = cross_validate(pipe, treino[attrs_reg], yr_tr, cv=tscv, scoring="neg_root_mean_squared_error")
        cv_reg[nome] = (float(-r["test_score"].mean()), float(r["test_score"].std()))
        print(f"   {nome:22s} RMSE={cv_reg[nome][0]:.3f}±{cv_reg[nome][1]:.3f}")
    nome_reg = min(cv_reg, key=lambda k: cv_reg[k][0])
    reg = regs[nome_reg].fit(treino[attrs_reg], yr_tr)
    rmse_teste = float(np.sqrt(mean_squared_error(yr_te, reg.predict(teste[attrs_reg]))))
    rmse_persistencia = float(np.sqrt(mean_squared_error(yr_te, teste["umidade"])))
    print(f"   -> {nome_reg}: RMSE teste={rmse_teste:.3f} | persistência (umidade atual)={rmse_persistencia:.3f}")

    # Série de exemplo: real x previsto (T1, últimos 7 dias do teste)
    ex = teste[teste["talhao"] == "T1"].tail(24 * 7)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.plot(ex["data_hora"] + pd.Timedelta(hours=HORIZONTE_H), ex[features.ALVO_REGRESSAO], color=AZUL, lw=2,
            label="Umidade real")
    ax.plot(ex["data_hora"] + pd.Timedelta(hours=HORIZONTE_H), reg.predict(ex[attrs_reg]), color=LARANJA, lw=2,
            label="Prevista 3 h antes")
    ax.axhline(LIMIAR_SECA, color=CINZA, lw=1, ls="--")
    ax.text(ex["data_hora"].iloc[0], LIMIAR_SECA + 0.8, "limiar de solo seco (40%)", fontsize=8, color="#555")
    ax.set_ylabel("Umidade do solo (%)")
    ax.legend(frameon=False, ncol=2, loc="upper right")
    ax.set_title("T1 — umidade real x prevista (últimos 7 dias do teste)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(REL / "regressao_real_x_prevista.png")
    plt.close(fig)

    # ------------------------------------------------ 6) salvar + registrar
    versao = datetime.now().strftime("%Y%m%d-%H%M%S")
    meta_comum = {"versao": versao, "horizonte_h": HORIZONTE_H, "limiar_seca": LIMIAR_SECA,
                  "treino_ate": str(corte), "amostras_treino": int(len(treino)), "amostras_teste": int(len(teste))}
    joblib.dump({"pipeline": clf, "atributos": attrs_clf, "algoritmo": escolhido, "limiar_decisao": 0.5,
                 **meta_comum}, config.ARQUIVO_CLASSIFICADOR)
    joblib.dump({"pipeline": reg, "atributos": attrs_reg, "algoritmo": nome_reg, **meta_comum},
                config.ARQUIVO_REGRESSOR)
    agora = datetime.now().replace(microsecond=0)
    id_clf = repositorio.registrar_modelo(
        nome="classificador_irrigacao", versao=versao, algoritmo=escolhido, tarefa="CLASSIFICACAO",
        data_treino=agora, metrica_cv=round(cv_res[escolhido]["accuracy"][0], 4),
        metrica_teste=round(comparacao["Modelo (" + escolhido + ")"]["acuracia"], 4),
        arquivo=str(config.ARQUIVO_CLASSIFICADOR.relative_to(config.RAIZ)),
        hash_arquivo=integridade.sha256_arquivo(config.ARQUIVO_CLASSIFICADOR))
    repositorio.registrar_modelo(
        nome="regressor_umidade", versao=versao, algoritmo=nome_reg, tarefa="REGRESSAO", data_treino=agora,
        metrica_cv=round(cv_reg[nome_reg][0], 4), metrica_teste=round(rmse_teste, 4),
        arquivo=str(config.ARQUIVO_REGRESSOR.relative_to(config.RAIZ)),
        hash_arquivo=integridade.sha256_arquivo(config.ARQUIVO_REGRESSOR))

    metricas_json = {
        **meta_comum, "limpeza": rel_limpeza, "correlacao_alvo_classificacao":
            corr[features.ALVO_CLASSIFICACAO].drop([features.ALVO_CLASSIFICACAO]).round(3).to_dict(),
        "atributos_classificacao": attrs_clf, "atributos_regressao": attrs_reg,
        "proporcao_irrigar_treino": float(y_tr.mean()), "proporcao_irrigar_teste": float(y_te.mean()),
        "cv_classificacao": cv_res, "algoritmo_escolhido": escolhido, "ablacao_todos_atributos_rf": ablacao,
        "relatorio_teste": classification_report(y_te, dec_modelo, target_names=rot2, output_dict=True),
        "comparacao_teste": comparacao, "erros_regra_fase2": motivos, "por_talhao": por_talhao.to_dict("index"),
        "importancias": importancias, "cv_regressao_rmse": cv_reg, "regressor_escolhido": nome_reg,
        "rmse_teste": rmse_teste, "rmse_persistencia": rmse_persistencia, "id_modelo_classificador": id_clf,
    }
    (REL / "metricas.json").write_text(json.dumps(metricas_json, indent=2, ensure_ascii=False, default=str),
                                       encoding="utf-8")
    print(f"Modelos salvos em {config.DIR_MODELOS} | relatórios em {REL}")


if __name__ == "__main__":
    main()

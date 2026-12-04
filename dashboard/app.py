"""Painel FarmTech Solutions — Fase 4.

Executar na raiz do repositório:   streamlit run dashboard/app.py
Requer .env configurado (veja .env.example) e usuário criado.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import func, select

from farmtech import auditoria, config, integridade, modelo, repositorio
from farmtech.auth import autenticar
from farmtech.db import engine, leitura, log_seguranca
from farmtech.regras import HORIZONTE_H, LIMIAR_SECA, LIMIAR_UMIDA

st.set_page_config(page_title="FarmTech · Painel da Fazenda", page_icon="🌱", layout="wide")

COR_TALHAO = {"T1": "#257de0", "T2": "#f47230", "T3": "#00b894", "T4": "#f2a600", "T5": "#ee7fac"}
COR_GRAVIDADE = {"Baixa": "#0aac23", "Média": "#fbb315", "Alta": "#f18a59", "Crítica": "#dc3c3d"}
ICONE_GRAVIDADE = {"Baixa": "🟢", "Média": "🟡", "Alta": "🟠", "Crítica": "🔴"}
LAYOUT = dict(margin=dict(l=10, r=10, t=80, b=10),
              legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title_text=""),
              hovermode="x unified", plot_bgcolor="rgba(0,0,0,0)")

st.markdown("""<style>
.block-container{padding-top:1.6rem}
div[data-testid="stMetricValue"]{font-size:1.5rem}
.rec{border-radius:10px;padding:14px 16px;border:1px solid rgba(128,128,128,.25);margin-bottom:8px}
.rec h4{margin:0 0 6px 0}.rec small{opacity:.75}
</style>""", unsafe_allow_html=True)


# =================================================================== sessão
def sessao_valida() -> bool:
    u = st.session_state.get("usuario")
    if not u:
        return False
    ultimo = st.session_state.get("ultima_atividade")
    if ultimo and datetime.now() - ultimo > timedelta(minutes=config.MINUTOS_SESSAO):
        auditoria.registrar("SESSAO_EXPIRADA", "", id_usuario=u.id, login=u.login)
        st.session_state.clear()
        st.session_state["aviso"] = "Sessão expirada por inatividade. Entre novamente."
        return False
    st.session_state["ultima_atividade"] = datetime.now()
    return True


def tela_login() -> None:
    _, meio, _ = st.columns([1, 1.2, 1])
    with meio:
        st.markdown("## 🌱 FarmTech Solutions")
        st.caption("Painel de monitoramento da fazenda · acesso restrito")
        if aviso := st.session_state.pop("aviso", None):
            st.info(aviso)
        with st.form("login"):
            login = st.text_input("Usuário")
            senha = st.text_input("Senha", type="password")
            ok = st.form_submit_button("Entrar", type="primary", use_container_width=True)
        if ok:
            usuario, msg = autenticar(login, senha)
            if usuario:
                st.session_state["usuario"] = usuario
                st.session_state["ultima_atividade"] = datetime.now()
                st.rerun()
            st.error(msg)
        st.caption(f"Após {config.MAX_TENTATIVAS_LOGIN} tentativas inválidas a conta é bloqueada por "
                   f"{config.MINUTOS_BLOQUEIO} min. Todas as tentativas são auditadas.")


try:
    config.chave_integridade()
    config.url_banco()
except config.ConfigError as e:
    st.error(f"Configuração incompleta: {e}")
    st.stop()

if not sessao_valida():
    tela_login()
    st.stop()

U = st.session_state["usuario"]


# =================================================================== dados
@st.cache_data(ttl=120, show_spinner=False)
def limites_dados():
    with engine().connect() as c:
        return c.execute(select(func.min(leitura.c.data_hora), func.max(leitura.c.data_hora))).one()


@st.cache_data(ttl=120, show_spinner="Consultando leituras…")
def ciclos(inicio, fim, ids):
    return repositorio.carregar_ciclos(inicio, fim, list(ids) or None)


@st.cache_data(ttl=300)
def talhoes_df():
    return repositorio.talhoes()


@st.cache_data(ttl=300)
def tipos_df():
    return repositorio.tipos_ocorrencia()


@st.cache_resource(show_spinner="Carregando modelo…")
def modelos_cache():
    return modelo.carregar()


def limpar_cache():
    ciclos.clear()
    st.cache_data.clear()


# =================================================================== sidebar
tal = talhoes_df()
tipos = tipos_df()
dmin, dmax = limites_dados()
if dmin is None:
    st.warning("Banco sem leituras. Rode `python -m scripts.setup_demo` ou carregue o histórico da Fase 3.")
    st.stop()
dmin, dmax = pd.Timestamp(dmin).date(), pd.Timestamp(dmax).date()

with st.sidebar:
    st.markdown(f"### 🌱 FarmTech\n**{U.nome}**  \n`{U.login}` · perfil **{U.perfil}**")
    if st.button("Sair", use_container_width=True):
        auditoria.registrar("LOGOUT", "", id_usuario=U.id, login=U.login)
        st.session_state.clear()
        st.rerun()
    st.divider()
    st.markdown("#### Filtros")
    periodo = st.date_input("Período", value=(max(dmin, dmax - timedelta(days=29)), dmax),
                            min_value=dmin, max_value=max(dmax, datetime.now().date()), format="DD/MM/YYYY")
    if isinstance(periodo, tuple) and len(periodo) == 2:
        ini_d, fim_d = periodo
    else:
        ini_d = fim_d = periodo[0] if isinstance(periodo, tuple) else periodo
    rot_tal = {f"{r.codigo} · {r.cultura or '-'}": r.id_talhao for r in tal.itertuples()}
    sel_tal = st.multiselect("Talhões", list(rot_tal), default=list(rot_tal))
    ids_tal = tuple(rot_tal[s] for s in sel_tal)
    sel_tipos = st.multiselect("Tipos de ocorrência", tipos["nome"].tolist(), default=tipos["nome"].tolist())
    ids_tipos = tipos.loc[tipos["nome"].isin(sel_tipos), "id_tipo_ocorrencia"].tolist()
    st.divider()
    st.caption(f"Dados de {dmin:%d/%m/%Y} a {dmax:%d/%m/%Y}. Sessão expira após "
               f"{config.MINUTOS_SESSAO} min sem uso.")

INI = datetime.combine(ini_d, time.min)
FIM = datetime.combine(fim_d, time.max).replace(microsecond=0)
if not ids_tal:
    st.warning("Selecione ao menos um talhão.")
    st.stop()

dados = ciclos(INI, FIM, ids_tal)
ocorr = repositorio.listar_ocorrencias(INI, FIM, list(ids_tal), ids_tipos or [-1])

st.markdown("## Painel da Fazenda")
st.caption(f"{ini_d:%d/%m/%Y} – {fim_d:%d/%m/%Y} · {len(ids_tal)} talhão(ões) · "
           f"{len(dados):,} ciclos de leitura · {len(ocorr)} ocorrência(s)".replace(",", "."))

abas = ["📊 Visão geral", "💧 Sensores", "🚿 Irrigação", "🤖 Previsões", "🐛 Ocorrências de campo"]
if U.pode("seguranca"):
    abas.append("🔐 Segurança")
tabs = st.tabs(abas)


def grafico_linha(df, y, titulo, unidade, faixas=None):
    fig = go.Figure()
    for cod, g in df.groupby("talhao"):
        fig.add_trace(go.Scatter(x=g["data_hora"], y=g[y], name=cod, mode="lines",
                                 line=dict(width=2, color=COR_TALHAO.get(cod)),
                                 hovertemplate=f"%{{y:.1f}} {unidade}"))
    for valor, texto in (faixas or []):
        fig.add_hline(y=valor, line=dict(color="#8a8a8a", dash="dash", width=1),
                      annotation_text=texto, annotation_position="top left", annotation_font_size=10)
    fig.update_layout(title=titulo, height=300, yaxis_title=unidade, **LAYOUT)
    return fig


# =================================================================== visão geral
with tabs[0]:
    try:
        mods = modelos_cache()
        estado = modelo.estado_atual()
        estado = estado[estado["id_talhao"].isin(ids_tal)]
        prev_agora = modelo.prever(mods, estado) if not estado.empty else pd.DataFrame()
    except modelo.ModeloAdulterado as e:
        st.error(f"⚠️ Modelo bloqueado por falha de integridade: {e}")
        prev_agora = pd.DataFrame()
    except FileNotFoundError as e:
        st.warning(str(e))
        prev_agora = pd.DataFrame()

    st.markdown(f"#### Recomendação do modelo agora (horizonte de {HORIZONTE_H} h)")
    cols = st.columns(max(1, len(prev_agora)))
    if not prev_agora.empty:
        prev_agora = prev_agora.sort_values("talhao")
    for col, r in zip(cols, prev_agora.itertuples()):
        irrigar = r.recomendacao == "IRRIGAR"
        cultura = tal.set_index("id_talhao").loc[r.id_talhao, "cultura"]
        bomba = "LIGADA" if r.bomba_ligada else "desligada"
        with col:
            st.markdown(
                f"<div class='rec'><h4>{'🚿' if irrigar else '✅'} {r.talhao} · {cultura}</h4>"
                f"<b>{'IRRIGAR' if irrigar else 'Não irrigar'}</b> — probabilidade de solo seco "
                f"{r.prob_seca:.0%}<br><small>Leitura de {r.data_hora:%d/%m %H:%M} · bomba {bomba}</small></div>",
                unsafe_allow_html=True)
            a, b = st.columns(2)
            a.metric("Umidade agora", f"{r.umidade:.1f}%", f"{r.delta_umid_1h:+.1f} na última hora")
            b.metric(f"Prevista em {HORIZONTE_H} h", f"{r.umidade_prevista:.1f}%",
                     f"{r.umidade_prevista - r.umidade:+.1f}", delta_color="normal")
            st.caption(f"pH {r.ph:.2f} · P {r.fosforo:.0f} · K {r.potassio:.0f} mg/dm³ · "
                       f"regra Fase 2: **{'irrigar' if r.decisao_regra_fase2 == 'IRRIGAR' else 'não irrigar'}**")
    if not prev_agora.empty and U.pode("gerar_previsao"):
        if st.button("💾 Registrar estas previsões no banco"):
            with engine().begin() as con:
                n = modelo.gravar_previsoes(mods, prev_agora, con)
                auditoria.registrar("PREVISAO_GERADA", f"{n} previsões on-line", id_usuario=U.id, login=U.login,
                                    con=con)
            st.success(f"{n} previsão(ões) registrada(s).")

    st.markdown("#### Resumo do período")
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Umidade média", f"{dados['umidade'].mean():.1f}%" if not dados.empty else "—")
    k2.metric("Ciclos com solo seco", f"{(dados['umidade'] < LIMIAR_SECA).mean():.0%}" if not dados.empty else "—",
              help=f"Leituras com umidade < {LIMIAR_SECA:.0f}%")
    k3.metric("Horas de bomba ligada", int(dados["bomba_ligada"].sum()) if not dados.empty else 0)
    k4.metric("Ocorrências", len(ocorr))
    k5.metric("Ocorrências graves", int((ocorr["gravidade"] >= 3).sum()) if not ocorr.empty else 0,
              help="Gravidade Alta ou Crítica")
    graves = ocorr[ocorr["gravidade"] >= 3].head(5)
    if not graves.empty:
        st.markdown("##### Alertas recentes")
        for r in graves.itertuples():
            st.warning(f"{ICONE_GRAVIDADE[r.gravidade_txt]} **{r.tipo}** em **{r.talhao}** — "
                       f"{r.data_hora_observacao:%d/%m %H:%M} · gravidade {r.gravidade_txt} · {r.observacao or ''}")

# =================================================================== sensores
with tabs[1]:
    if dados.empty:
        st.info("Sem leituras no período.")
    else:
        st.plotly_chart(grafico_linha(dados, "umidade", "Umidade do solo", "%",
                                      [(LIMIAR_SECA, "seco"), (LIMIAR_UMIDA, "úmido")]), use_container_width=True)
        c1, c2, c3 = st.columns(3)
        c1.plotly_chart(grafico_linha(dados, "ph", "pH do solo", "pH", [(5.5, "5,5"), (7.5, "7,5")]),
                        use_container_width=True)
        c2.plotly_chart(grafico_linha(dados, "fosforo", "Fósforo (P)", "mg/dm³"), use_container_width=True)
        c3.plotly_chart(grafico_linha(dados, "potassio", "Potássio (K)", "mg/dm³"), use_container_width=True)
        falhas = dados[["umidade", "ph", "fosforo", "potassio"]].isna().sum()
        st.caption("Leituras ausentes ou fora de faixa no período (tratadas antes do modelo): "
                   + " · ".join(f"{k} {v}" for k, v in falhas.items()))
        with st.expander("Ver tabela de leituras"):
            st.dataframe(dados.drop(columns=["id_talhao"]).sort_values("data_hora", ascending=False),
                         use_container_width=True, hide_index=True)

# =================================================================== irrigação
with tabs[2]:
    if dados.empty:
        st.info("Sem dados no período.")
    else:
        ult = dados.sort_values("data_hora").groupby("talhao").tail(1)
        cols = st.columns(len(ult))
        for col, r in zip(cols, ult.itertuples()):
            col.metric(f"Bomba {r.talhao}", "🟢 LIGADA" if r.bomba_ligada else "⚪ Desligada",
                       f"último ciclo {r.data_hora:%d/%m %H:%M}", delta_color="off")
        por_dia = (dados.assign(dia=dados["data_hora"].dt.date).groupby(["dia", "talhao"])["bomba_ligada"].sum()
                   .reset_index(name="horas"))
        fig = px.bar(por_dia, x="dia", y="horas", color="talhao", barmode="group",
                     color_discrete_map=COR_TALHAO, labels={"horas": "Horas de irrigação", "dia": ""})
        fig.update_traces(marker_line_width=0)
        fig.update_layout(title="Horas de bomba ligada por dia", height=320, **{**LAYOUT, "hovermode": "closest"})
        st.plotly_chart(fig, use_container_width=True)
        acs = repositorio.acionamentos(INI, FIM)
        acs = acs[acs["talhao"].isin(ult["talhao"])]
        st.markdown(f"**{len(acs)} acionamentos no período**")
        st.dataframe(acs.sort_values("data_hora_inicio", ascending=False), use_container_width=True,
                     hide_index=True)

# =================================================================== previsões
with tabs[3]:
    prevs = repositorio.listar_previsoes(INI, FIM, list(ids_tal))
    met_path = config.DIR_RELATORIOS / "metricas.json"
    met = json.loads(met_path.read_text(encoding="utf-8")) if met_path.exists() else {}
    if met:
        nome_mod = f"Modelo ({met['algoritmo_escolhido']})"
        cmp = met["comparacao_teste"]
        st.markdown(f"#### Modelo em uso: {met['algoritmo_escolhido']} · versão `{met['versao']}`")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Acurácia (validação cruzada)", f"{met['cv_classificacao'][met['algoritmo_escolhido']]['accuracy'][0]:.1%}")
        m2.metric("Acurácia no teste", f"{cmp[nome_mod]['acuracia']:.1%}",
                  f"{(cmp[nome_mod]['acuracia'] - cmp['Regra fixa da Fase 2']['acuracia']) * 100:+.1f} p.p. vs regra")
        m3.metric("Recall (detecta necessidade)", f"{cmp[nome_mod]['recall']:.1%}",
                  f"regra Fase 2: {cmp['Regra fixa da Fase 2']['recall']:.1%}", delta_color="off")
        m4.metric(f"RMSE umidade em {HORIZONTE_H} h", f"{met['rmse_teste']:.2f} p.p.",
                  f"persistência: {met['rmse_persistencia']:.2f}", delta_color="off")

    st.markdown("#### Previsões registradas no período")
    if prevs.empty:
        st.info("Nenhuma previsão no período selecionado. Ajuste o filtro (as retroativas cobrem o período de teste "
                "do modelo) ou registre previsões na Visão geral.")
    else:
        conferidas = prevs[prevs["acertou"].notna()]
        a, b, c = st.columns(3)
        a.metric("Previsões", len(prevs))
        b.metric("Taxa de acerto das recomendações",
                 f"{(conferidas['acertou'] == 'S').mean():.1%}" if len(conferidas) else "—",
                 help="Recomendação conferida com o que aconteceu no horizonte de 3 h")
        c.metric("Recomendou irrigar", f"{(prevs['recomendacao'] == 'IRRIGAR').mean():.0%}")
        if len(conferidas):
            por_t = (conferidas.assign(ok=conferidas["acertou"].eq("S")).groupby("talhao")["ok"].mean()
                     .reset_index(name="taxa"))
            fig = px.bar(por_t, x="talhao", y="taxa", color="talhao", color_discrete_map=COR_TALHAO, text_auto=".0%",
                         labels={"taxa": "Taxa de acerto", "talhao": ""})
            fig.update_layout(title="Taxa de acerto por talhão", height=280, showlegend=False,
                              yaxis_tickformat=".0%", yaxis_range=[0, 1.05], **{**LAYOUT, "hovermode": "closest"})
            fig2 = go.Figure()
            for cod, g in prevs.sort_values("data_hora_referencia").groupby("talhao"):
                fig2.add_trace(go.Scatter(x=g["data_hora_referencia"], y=g["prob_seca"], name=cod, mode="lines+markers",
                                          line=dict(width=1.2, color=COR_TALHAO.get(cod)), marker=dict(size=8),
                                          hovertemplate="%{y:.0%}"))
            fig2.add_hline(y=0.5, line=dict(color="#8a8a8a", dash="dash", width=1),
                           annotation_text="limiar de decisão", annotation_font_size=10)
            fig2.update_layout(title="Probabilidade de solo seco em 3 h", height=280, yaxis_tickformat=".0%",
                               yaxis_range=[0, 1.02], **LAYOUT)
            g1, g2 = st.columns([1, 2])
            g1.plotly_chart(fig, use_container_width=True)
            g2.plotly_chart(fig2, use_container_width=True)
        st.dataframe(prevs[["data_hora_referencia", "talhao", "prob_seca", "umidade_prevista", "classe_prevista",
                            "recomendacao", "decisao_regra_fase2", "classe_real", "acertou", "versao_modelo"]],
                     use_container_width=True, hide_index=True,
                     column_config={"prob_seca": st.column_config.ProgressColumn("P(seco)", min_value=0, max_value=1,
                                                                                 format="percent")})
    if met:
        with st.expander("Avaliação completa do modelo (treino)"):
            i1, i2 = st.columns(2)
            i1.image(str(config.DIR_RELATORIOS / "comparacao_regra_fase2.png"))
            i2.image(str(config.DIR_RELATORIOS / "cv_comparacao.png"))
            i3, i4 = st.columns(2)
            i3.image(str(config.DIR_RELATORIOS / "matriz_confusao_modelo.png"))
            i4.image(str(config.DIR_RELATORIOS / "matriz_confusao_regra.png"))

# =================================================================== ocorrências
with tabs[4]:
    if not ocorr.empty:
        oc = ocorr.assign(mes=ocorr["data_hora_observacao"].dt.to_period("M").astype(str))
        g1, g2 = st.columns(2)
        cont = oc.groupby(["talhao", "categoria"]).size().reset_index(name="qtd")
        fig = px.bar(cont, x="talhao", y="qtd", color="categoria", barmode="group",
                     color_discrete_sequence=["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
                     labels={"qtd": "Ocorrências", "talhao": "", "categoria": "Categoria"})
        fig.update_layout(title="Ocorrências por talhão e categoria", height=300, **{**LAYOUT, "hovermode": "closest"})
        g1.plotly_chart(fig, use_container_width=True)
        tl = px.scatter(oc, x="data_hora_observacao", y="talhao", color="gravidade_txt",
                        color_discrete_map=COR_GRAVIDADE, hover_data=["tipo", "observacao"],
                        category_orders={"gravidade_txt": list(COR_GRAVIDADE),
                                         "talhao": sorted(oc["talhao"].unique(), reverse=True)},
                        labels={"data_hora_observacao": "", "talhao": "", "gravidade_txt": "Gravidade"})
        tl.update_traces(marker=dict(size=12, line=dict(width=2, color="white")))
        tl.update_layout(title="Linha do tempo das ocorrências", height=300, **{**LAYOUT, "hovermode": "closest"})
        g2.plotly_chart(tl, use_container_width=True)
        pragas_mes = (oc[oc["categoria"] == "PRAGA"].pivot_table(index="talhao", columns="mes", values="id_ocorrencia",
                                                                aggfunc="count", fill_value=0))
        if not pragas_mes.empty:
            st.markdown("**Ocorrências de praga por talhão no mês**")
            st.dataframe(pragas_mes, use_container_width=True)
        ocorr["gravidade_txt"] = ocorr["gravidade_txt"].map(lambda g: f"{ICONE_GRAVIDADE[g]} {g}")
        st.dataframe(ocorr[["id_ocorrencia", "data_hora_observacao", "talhao", "tipo", "gravidade_txt", "origem",
                            "observacao", "registrado_por", "data_hora_alteracao"]],
                     use_container_width=True, hide_index=True,
                     column_config={"gravidade_txt": "gravidade", "id_ocorrencia": "id"})
    else:
        st.info("Nenhuma ocorrência no período/filtros selecionados.")

    if U.pode("registrar_ocorrencia"):
        st.markdown("#### ➕ Registrar nova ocorrência")
        with st.form("nova_ocorrencia", clear_on_submit=True):
            f1, f2, f3 = st.columns(3)
            t_sel = f1.selectbox("Talhão", list(rot_tal))
            tipo_sel = f2.selectbox("Tipo", tipos["nome"].tolist())
            grav = f3.select_slider("Gravidade", options=[1, 2, 3, 4], value=2,
                                    format_func=lambda g: repositorio.GRAVIDADES[g])
            f4, f5, f6 = st.columns(3)
            dia = f4.date_input("Data da observação", value=datetime.now().date(), format="DD/MM/YYYY",
                                max_value=datetime.now().date())
            hora = f5.time_input("Hora", value=datetime.now().time().replace(second=0, microsecond=0))
            origem = f6.radio("Origem", ["RONDA", "CAMERA"], horizontal=True,
                              format_func=lambda o: "Ronda" if o == "RONDA" else "Câmera")
            obs = st.text_area("Observação", max_chars=500,
                               placeholder="O que foi visto, área afetada, foto/câmera de referência…")
            if st.form_submit_button("Registrar ocorrência", type="primary"):
                quando = datetime.combine(dia, hora)
                if quando > datetime.now():
                    st.error("A data/hora da observação não pode estar no futuro.")
                else:
                    id_tipo = int(tipos.loc[tipos["nome"] == tipo_sel, "id_tipo_ocorrencia"].iloc[0])
                    novo = repositorio.criar_ocorrencia(rot_tal[t_sel], id_tipo, U.id, quando, grav, origem, obs,
                                                        login=U.login)
                    st.success(f"Ocorrência #{novo} registrada e selada (HMAC).")
                    limpar_cache()

    if U.pode("editar_ocorrencia") and not ocorr.empty:
        with st.expander("✏️ Corrigir uma ocorrência (alteração fica auditada)"):
            id_ed = st.selectbox("Ocorrência", ocorr["id_ocorrencia"].tolist(),
                                 format_func=lambda i: (lambda r: f"#{i} · {r.talhao} · {r.tipo} · "
                                                        f"{r.data_hora_observacao:%d/%m %H:%M}")(
                                     ocorr.set_index("id_ocorrencia").loc[i]))
            atual = ocorr.set_index("id_ocorrencia").loc[id_ed]
            with st.form("editar"):
                e1, e2 = st.columns(2)
                n_grav = e1.select_slider("Gravidade", options=[1, 2, 3, 4], value=int(atual["gravidade"]),
                                          format_func=lambda g: repositorio.GRAVIDADES[g])
                n_tipo = e2.selectbox("Tipo", tipos["nome"].tolist(), index=tipos["nome"].tolist().index(atual["tipo"]))
                n_obs = st.text_area("Observação", value=atual["observacao"] or "", max_chars=500)
                if st.form_submit_button("Salvar alteração"):
                    try:
                        repositorio.atualizar_ocorrencia(
                            int(id_ed), U.id, U.login, gravidade=int(n_grav), observacao=n_obs.strip() or None,
                            id_tipo_ocorrencia=int(tipos.loc[tipos["nome"] == n_tipo, "id_tipo_ocorrencia"].iloc[0]))
                        st.success("Ocorrência atualizada; selo recalculado e alteração registrada no log.")
                        limpar_cache()
                    except PermissionError as e:
                        st.error(str(e))

# =================================================================== segurança
if U.pode("seguranca"):
    with tabs[5]:
        st.markdown("#### Verificação de integridade")
        if st.button("🔎 Verificar integridade agora", type="primary"):
            with st.spinner("Recalculando selos HMAC…"):
                res = integridade.verificar_tudo()
                total_log, quebras = auditoria.verificar_cadeia()
            linhas = [{"tabela": r.tabela, "registros": r.total, "adulterados": len(r.invalidos),
                       "ids": ", ".join(map(str, r.invalidos[:15])), "status": "✅ íntegro" if r.integro else "❌ ADULTERADO"}
                      for r in res]
            linhas.append({"tabela": "log_seguranca (cadeia)", "registros": total_log, "adulterados": len(quebras),
                           "ids": ", ".join(map(str, quebras[:15])), "status": "✅ íntegro" if not quebras else "❌ QUEBRADA"})
            st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)
            if any(not r.integro for r in res) or quebras:
                st.error("Foram detectados registros alterados fora do sistema. O evento foi registrado no log.")
                auditoria.registrar("INTEGRIDADE_VIOLADA", "; ".join(f"{l['tabela']}: {l['ids']}" for l in linhas
                                                                     if l["adulterados"]), id_usuario=U.id,
                                    login=U.login)
            else:
                st.success("Todos os registros conferem com seus selos.")
            auditoria.registrar("VERIFICACAO_INTEGRIDADE", f"executada pelo painel", id_usuario=U.id, login=U.login)

        st.markdown("#### Trilha de auditoria")
        with engine().connect() as c:
            log = pd.read_sql(select(log_seguranca.c.id_log, log_seguranca.c.data_hora, log_seguranca.c.login_informado,
                                     log_seguranca.c.evento, log_seguranca.c.detalhe, log_seguranca.c.hash_registro)
                              .order_by(log_seguranca.c.id_log.desc()).limit(500), c)
        eventos = st.multiselect("Eventos", sorted(log["evento"].unique()), default=[])
        if eventos:
            log = log[log["evento"].isin(eventos)]
        resumo = log["evento"].value_counts()
        s1, s2, s3 = st.columns(3)
        s1.metric("Logins com sucesso", int(resumo.get("LOGIN_OK", 0)))
        s2.metric("Logins falhos", int(resumo.get("LOGIN_FALHA", 0) + resumo.get("LOGIN_BLOQUEADO", 0)))
        s3.metric("Contas bloqueadas", int(resumo.get("CONTA_BLOQUEADA", 0)))
        log["hash_registro"] = log["hash_registro"].str[:16] + "…"
        st.dataframe(log, use_container_width=True, hide_index=True)

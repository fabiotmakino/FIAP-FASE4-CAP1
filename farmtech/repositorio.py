"""Consultas e gravações usadas pelo treino, pelos scripts e pelo painel."""
from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import and_, insert, select, update

from . import auditoria, integridade
from .db import (acionamento, bomba, cultura, engine, leitura, modelo_ml, ocorrencia, plantio, previsao,
                 sensor, talhao, tipo_ocorrencia, tipo_sensor, usuario)

GRAVIDADES = {1: "Baixa", 2: "Média", 3: "Alta", 4: "Crítica"}


def _df(stmt, **kw) -> pd.DataFrame:
    with engine().connect() as con:
        return pd.read_sql(stmt, con, **kw)


# ------------------------------------------------------------ cadastros
def talhoes() -> pd.DataFrame:
    """Talhões com a cultura em campo (plantio sem colheita)."""
    stmt = (select(talhao.c.id_talhao, talhao.c.codigo, talhao.c.nome, talhao.c.area_ha, talhao.c.tipo_solo,
                   cultura.c.nome.label("cultura"))
            .select_from(talhao.outerjoin(plantio, and_(plantio.c.id_talhao == talhao.c.id_talhao,
                                                        plantio.c.data_colheita.is_(None)))
                         .outerjoin(cultura, cultura.c.id_cultura == plantio.c.id_cultura))
            .order_by(talhao.c.codigo))
    return _df(stmt)


def tipos_ocorrencia() -> pd.DataFrame:
    return _df(select(tipo_ocorrencia).order_by(tipo_ocorrencia.c.categoria, tipo_ocorrencia.c.nome))


def faixas_sensores() -> dict[str, tuple[float, float]]:
    df = _df(select(tipo_sensor))
    return {r.grandeza: (r.valor_min_valido, r.valor_max_valido) for r in df.itertuples()}


# -------------------------------------------------------------- leituras
def carregar_ciclos(inicio: datetime | None = None, fim: datetime | None = None,
                    ids_talhao: list[int] | None = None) -> pd.DataFrame:
    """Uma linha por talhão e ciclo horário, com as quatro grandezas e o estado da bomba."""
    cond = []
    if inicio is not None:
        cond.append(leitura.c.data_hora >= inicio)
    if fim is not None:
        cond.append(leitura.c.data_hora <= fim)
    if ids_talhao:
        cond.append(sensor.c.id_talhao.in_(ids_talhao))
    stmt = (select(sensor.c.id_talhao, talhao.c.codigo.label("talhao"), leitura.c.data_hora,
                   tipo_sensor.c.grandeza, leitura.c.valor, leitura.c.status_qualidade)
            .select_from(leitura.join(sensor, sensor.c.id_sensor == leitura.c.id_sensor)
                         .join(tipo_sensor, tipo_sensor.c.id_tipo_sensor == sensor.c.id_tipo_sensor)
                         .join(talhao, talhao.c.id_talhao == sensor.c.id_talhao))
            .where(*cond))
    longo = _df(stmt)
    if longo.empty:
        return pd.DataFrame(columns=["id_talhao", "talhao", "data_hora", "umidade", "ph", "fosforo",
                                     "potassio", "bomba_ligada"])
    longo["data_hora"] = pd.to_datetime(longo["data_hora"])
    # Leituras marcadas como fora de faixa não entram como valor
    longo.loc[longo["status_qualidade"] != "OK", "valor"] = None
    largo = (longo.drop_duplicates(["id_talhao", "data_hora", "grandeza"])
             .set_index(["id_talhao", "talhao", "data_hora", "grandeza"])["valor"].unstack("grandeza")
             .rename(columns=str.lower).reset_index())
    largo.columns.name = None
    for c in ("umidade", "ph", "fosforo", "potassio"):
        if c not in largo:
            largo[c] = float("nan")

    # Estado da bomba: o ciclo está dentro de algum acionamento?
    acs = _df(select(bomba.c.id_talhao, acionamento.c.data_hora_inicio, acionamento.c.data_hora_fim,
                     acionamento.c.origem)
              .select_from(acionamento.join(bomba, bomba.c.id_bomba == acionamento.c.id_bomba)))
    largo["bomba_ligada"] = 0
    if not acs.empty:
        acs["data_hora_inicio"] = pd.to_datetime(acs["data_hora_inicio"])
        acs["data_hora_fim"] = pd.to_datetime(acs["data_hora_fim"])
        ligado = set()
        for r in acs.itertuples():
            for h in pd.date_range(r.data_hora_inicio, r.data_hora_fim, freq="h", inclusive="left"):
                ligado.add((r.id_talhao, h))
        largo["bomba_ligada"] = [int((t, d) in ligado) for t, d in zip(largo["id_talhao"], largo["data_hora"])]
    return largo.sort_values(["id_talhao", "data_hora"]).reset_index(drop=True)


def acionamentos(inicio=None, fim=None) -> pd.DataFrame:
    cond = []
    if inicio is not None:
        cond.append(acionamento.c.data_hora_inicio >= inicio)
    if fim is not None:
        cond.append(acionamento.c.data_hora_inicio <= fim)
    stmt = (select(acionamento.c.id_acionamento, talhao.c.codigo.label("talhao"), bomba.c.codigo.label("bomba"),
                   acionamento.c.data_hora_inicio, acionamento.c.data_hora_fim, acionamento.c.origem)
            .select_from(acionamento.join(bomba, bomba.c.id_bomba == acionamento.c.id_bomba)
                         .join(talhao, talhao.c.id_talhao == bomba.c.id_talhao))
            .where(*cond).order_by(acionamento.c.data_hora_inicio))
    return _df(stmt)


# ------------------------------------------------------------ ocorrências
def listar_ocorrencias(inicio=None, fim=None, ids_talhao=None, ids_tipo=None) -> pd.DataFrame:
    cond = []
    if inicio is not None:
        cond.append(ocorrencia.c.data_hora_observacao >= inicio)
    if fim is not None:
        cond.append(ocorrencia.c.data_hora_observacao <= fim)
    if ids_talhao:
        cond.append(ocorrencia.c.id_talhao.in_(ids_talhao))
    if ids_tipo:
        cond.append(ocorrencia.c.id_tipo_ocorrencia.in_(ids_tipo))
    stmt = (select(ocorrencia.c.id_ocorrencia, ocorrencia.c.data_hora_observacao, talhao.c.codigo.label("talhao"),
                   tipo_ocorrencia.c.nome.label("tipo"), tipo_ocorrencia.c.categoria, ocorrencia.c.gravidade,
                   ocorrencia.c.origem, ocorrencia.c.observacao, usuario.c.login.label("registrado_por"),
                   ocorrencia.c.data_hora_registro, ocorrencia.c.data_hora_alteracao,
                   ocorrencia.c.id_talhao, ocorrencia.c.id_tipo_ocorrencia)
            .select_from(ocorrencia.join(talhao, talhao.c.id_talhao == ocorrencia.c.id_talhao)
                         .join(tipo_ocorrencia,
                               tipo_ocorrencia.c.id_tipo_ocorrencia == ocorrencia.c.id_tipo_ocorrencia)
                         .join(usuario, usuario.c.id_usuario == ocorrencia.c.id_usuario))
            .where(*cond).order_by(ocorrencia.c.data_hora_observacao.desc()))
    df = _df(stmt)
    df["gravidade_txt"] = df["gravidade"].map(GRAVIDADES)
    return df


def criar_ocorrencia(id_talhao: int, id_tipo: int, id_usuario: int, data_hora_obs: datetime, gravidade: int,
                     origem: str, observacao: str, login: str = "", con=None) -> int:
    def _faz(c):
        agora = datetime.now().replace(microsecond=0)
        valores = dict(id_talhao=int(id_talhao), id_tipo_ocorrencia=int(id_tipo), id_usuario=int(id_usuario),
                       data_hora_observacao=data_hora_obs.replace(microsecond=0, second=0),
                       gravidade=int(gravidade), origem=origem, observacao=(observacao or "").strip()[:500] or None,
                       data_hora_registro=agora, data_hora_alteracao=None)
        novo_id = c.execute(insert(ocorrencia).values(**valores).returning(ocorrencia.c.id_ocorrencia)).scalar_one()
        valores["id_ocorrencia"] = novo_id
        c.execute(update(ocorrencia).where(ocorrencia.c.id_ocorrencia == novo_id)
                  .values(hash_integridade=integridade.selar("ocorrencia", valores)))
        auditoria.registrar("OCORRENCIA_CRIADA",
                            f"id={novo_id} talhao={id_talhao} tipo={id_tipo} gravidade={gravidade}",
                            id_usuario=id_usuario, login=login, con=c)
        return novo_id

    if con is not None:
        return _faz(con)
    with engine().begin() as c:
        return _faz(c)


def atualizar_ocorrencia(id_ocorrencia: int, id_usuario: int, login: str, **campos) -> None:
    """Altera uma ocorrência pelo painel: recalcula o selo e registra o antes/depois na auditoria."""
    permitidos = {"gravidade", "observacao", "id_tipo_ocorrencia", "origem"}
    campos = {k: v for k, v in campos.items() if k in permitidos}
    with engine().begin() as c:
        atual = dict(c.execute(select(ocorrencia).where(ocorrencia.c.id_ocorrencia == id_ocorrencia))
                     .mappings().one())
        violado = not integridade.confere("ocorrencia", atual)
        if not violado:
            _aplicar_edicao(c, id_ocorrencia, atual, campos, id_usuario, login)
    if violado:
        # Fora da transação da edição, para que o evento não seja desfeito junto
        auditoria.registrar("INTEGRIDADE_VIOLADA", f"ocorrencia id={id_ocorrencia} com selo inválido "
                            "antes da edição; edição bloqueada", id_usuario=id_usuario, login=login)
        raise PermissionError("Registro com selo de integridade inválido: edição bloqueada; acione o ADMIN.")


def _aplicar_edicao(c, id_ocorrencia, atual, campos, id_usuario, login) -> None:
    mudancas = {k: (atual[k], v) for k, v in campos.items() if atual[k] != v}
    if not mudancas:
        return
    novo = {**atual, **campos, "data_hora_alteracao": datetime.now().replace(microsecond=0)}
    c.execute(update(ocorrencia).where(ocorrencia.c.id_ocorrencia == id_ocorrencia).values(
        **campos, data_hora_alteracao=novo["data_hora_alteracao"],
        hash_integridade=integridade.selar("ocorrencia", novo)))
    detalhe = "; ".join(f"{k}: {a!r} -> {d!r}" for k, (a, d) in mudancas.items())
    auditoria.registrar("OCORRENCIA_ALTERADA", f"id={id_ocorrencia} {detalhe}", id_usuario=id_usuario,
                        login=login, con=c)


# ------------------------------------------------------- modelo/previsões
def registrar_modelo(**valores) -> int:
    with engine().begin() as c:
        return c.execute(insert(modelo_ml).values(**valores).returning(modelo_ml.c.id_modelo)).scalar_one()


def modelo_mais_recente(tarefa: str = "CLASSIFICACAO") -> dict | None:
    with engine().connect() as c:
        r = c.execute(select(modelo_ml).where(modelo_ml.c.tarefa == tarefa)
                      .order_by(modelo_ml.c.data_treino.desc(), modelo_ml.c.id_modelo.desc()).limit(1)
                      ).mappings().first()
    return dict(r) if r else None


def salvar_previsao(con, **valores) -> int:
    valores["data_hora_referencia"] = pd.Timestamp(valores["data_hora_referencia"]).to_pydatetime()
    existente = con.execute(select(previsao.c.id_previsao).where(
        previsao.c.id_talhao == valores["id_talhao"], previsao.c.id_modelo == valores["id_modelo"],
        previsao.c.data_hora_referencia == valores["data_hora_referencia"])).scalar()
    if existente:
        return existente
    novo_id = con.execute(insert(previsao).values(**valores).returning(previsao.c.id_previsao)).scalar_one()
    valores["id_previsao"] = novo_id
    con.execute(update(previsao).where(previsao.c.id_previsao == novo_id)
                .values(hash_integridade=integridade.selar("previsao", valores)))
    return novo_id


def listar_previsoes(inicio=None, fim=None, ids_talhao=None) -> pd.DataFrame:
    cond = []
    if inicio is not None:
        cond.append(previsao.c.data_hora_referencia >= inicio)
    if fim is not None:
        cond.append(previsao.c.data_hora_referencia <= fim)
    if ids_talhao:
        cond.append(previsao.c.id_talhao.in_(ids_talhao))
    stmt = (select(previsao, talhao.c.codigo.label("talhao"), modelo_ml.c.versao.label("versao_modelo"))
            .select_from(previsao.join(talhao, talhao.c.id_talhao == previsao.c.id_talhao)
                         .join(modelo_ml, modelo_ml.c.id_modelo == previsao.c.id_modelo))
            .where(*cond).order_by(previsao.c.data_hora_referencia.desc()))
    return _df(stmt)

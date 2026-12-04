"""Modelo físico do banco da FarmTech (fonte única da verdade).

As tabelas são declaradas com SQLAlchemy Core, o que permite:
  * rodar no Oracle (produção / FIAP) e no SQLite (demonstração local);
  * gerar o DDL Oracle (database/ddl/farmtech_oracle.sql) importado no
    Oracle SQL Developer Data Modeler para montar o DER e o modelo lógico;
  * gerar o dicionário de dados a partir dos comentários de cada coluna.
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy import (
    CheckConstraint, Column, DateTime, ForeignKey, Identity, Integer, MetaData,
    Numeric, String, Table, UniqueConstraint, create_engine,
)
from sqlalchemy.engine import Engine

from . import config

# Convenção de nomes: toda PK/FK/UNIQUE/CHECK ganha nome legível no Oracle
metadata = MetaData(naming_convention={
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
})


def _id(nome: str, comentario: str) -> Column:
    return Column(nome, Integer, Identity(start=1), primary_key=True, comment=comentario)


def _num(nome: str, p: int, s: int, comentario: str, nullable: bool = True) -> Column:
    return Column(nome, Numeric(p, s, asdecimal=False), nullable=nullable, comment=comentario)


def _hash() -> Column:
    return Column("hash_integridade", String(64), nullable=True,
                  comment="HMAC-SHA256 do conteúdo do registro (verificação de integridade)")


# ------------------------------------------------------------ cadastros
cultura = Table(
    "cultura", metadata,
    _id("id_cultura", "Identificador da cultura"),
    Column("nome", String(60), nullable=False, unique=True, comment="Nome comum da cultura (ex.: Soja)"),
    Column("nome_cientifico", String(100), comment="Nome científico"),
    _num("umidade_min_ideal", 5, 2, "Umidade do solo mínima ideal (%)"),
    _num("umidade_max_ideal", 5, 2, "Umidade do solo máxima ideal (%)"),
    _num("ph_min_ideal", 4, 2, "pH mínimo ideal"),
    _num("ph_max_ideal", 4, 2, "pH máximo ideal"),
    comment="Culturas agrícolas manejadas pela fazenda",
)

talhao = Table(
    "talhao", metadata,
    _id("id_talhao", "Identificador do talhão"),
    Column("codigo", String(10), nullable=False, unique=True, comment="Código curto do talhão (ex.: T1)"),
    Column("nome", String(60), nullable=False, comment="Nome descritivo do talhão"),
    _num("area_ha", 8, 2, "Área do talhão em hectares", nullable=False),
    Column("tipo_solo", String(30), comment="Textura do solo (arenoso, argiloso, misto)"),
    _num("latitude", 9, 6, "Latitude do centróide"),
    _num("longitude", 9, 6, "Longitude do centróide"),
    CheckConstraint("area_ha > 0", name="ck_talhao_area"),
    comment="Divisão física da fazenda onde ocorre o manejo",
)

plantio = Table(
    "plantio", metadata,
    _id("id_plantio", "Identificador do plantio"),
    Column("id_talhao", Integer, ForeignKey("talhao.id_talhao", name="fk_plantio_talhao"), nullable=False,
           comment="Talhão plantado"),
    Column("id_cultura", Integer, ForeignKey("cultura.id_cultura", name="fk_plantio_cultura"), nullable=False,
           comment="Cultura plantada"),
    Column("data_plantio", DateTime, nullable=False, comment="Data do plantio"),
    Column("data_colheita_prevista", DateTime, comment="Data prevista de colheita"),
    Column("data_colheita", DateTime, comment="Data efetiva de colheita (nula enquanto em campo)"),
    UniqueConstraint("id_talhao", "id_cultura", "data_plantio", name="uq_plantio"),
    comment="Associativa N:N entre TALHAO e CULTURA ao longo das safras",
)

tipo_sensor = Table(
    "tipo_sensor", metadata,
    _id("id_tipo_sensor", "Identificador do tipo de sensor"),
    Column("grandeza", String(20), nullable=False, unique=True,
           comment="Grandeza medida: UMIDADE, PH, FOSFORO, POTASSIO"),
    Column("descricao", String(100), comment="Descrição do sensor/medição"),
    Column("unidade", String(10), nullable=False, comment="Unidade de medida (%, pH, mg/dm3)"),
    _num("valor_min_valido", 8, 2, "Menor valor fisicamente válido (abaixo = fora de faixa)", nullable=False),
    _num("valor_max_valido", 8, 2, "Maior valor fisicamente válido (acima = fora de faixa)", nullable=False),
    comment="Domínio dos tipos de sensores e suas faixas válidas",
)

sensor = Table(
    "sensor", metadata,
    _id("id_sensor", "Identificador do sensor"),
    Column("codigo", String(20), nullable=False, unique=True, comment="Código do sensor no ESP32 (ex.: T1-UMID)"),
    Column("id_talhao", Integer, ForeignKey("talhao.id_talhao", name="fk_sensor_talhao"), nullable=False,
           comment="Talhão onde o sensor está instalado"),
    Column("id_tipo_sensor", Integer, ForeignKey("tipo_sensor.id_tipo_sensor", name="fk_sensor_tipo"),
           nullable=False, comment="Tipo/grandeza do sensor"),
    Column("modelo", String(40), comment="Modelo físico (DHT22, LDR, botão...)"),
    Column("data_instalacao", DateTime, nullable=False, comment="Data de instalação"),
    Column("ativo", String(1), nullable=False, server_default="S", comment="S = ativo, N = desativado"),
    CheckConstraint("ativo IN ('S','N')", name="ck_sensor_ativo"),
    comment="Sensores físicos instalados nos talhões",
)

leitura = Table(
    "leitura", metadata,
    _id("id_leitura", "Identificador da leitura"),
    Column("id_sensor", Integer, ForeignKey("sensor.id_sensor", name="fk_leitura_sensor"), nullable=False,
           comment="Sensor que gerou a leitura"),
    Column("data_hora", DateTime, nullable=False, comment="Instante da leitura (ciclo horário)"),
    _num("valor", 8, 2, "Valor medido (nulo = falha de leitura)"),
    Column("status_qualidade", String(12), nullable=False, server_default="OK",
           comment="OK, AUSENTE ou FORA_FAIXA (classificado na carga)"),
    _hash(),
    UniqueConstraint("id_sensor", "data_hora", name="uq_leitura_sensor_instante"),
    CheckConstraint("status_qualidade IN ('OK','AUSENTE','FORA_FAIXA')", name="ck_leitura_status"),
    comment="Leituras dos sensores (histórico da Fase 3)",
)

bomba = Table(
    "bomba", metadata,
    _id("id_bomba", "Identificador da bomba"),
    Column("codigo", String(20), nullable=False, unique=True, comment="Código da bomba/relé"),
    Column("id_talhao", Integer, ForeignKey("talhao.id_talhao", name="fk_bomba_talhao"), nullable=False,
           comment="Talhão atendido pela bomba"),
    _num("vazao_lh", 8, 2, "Vazão nominal (litros/hora)"),
    comment="Atuadores de irrigação (relé + bomba)",
)

usuario = Table(
    "usuario", metadata,
    _id("id_usuario", "Identificador do usuário"),
    Column("login", String(40), nullable=False, unique=True, comment="Login de acesso ao painel"),
    Column("nome", String(100), nullable=False, comment="Nome completo"),
    Column("perfil", String(12), nullable=False, comment="ADMIN, OPERADOR ou LEITOR"),
    Column("senha_hash", String(128), nullable=False, comment="PBKDF2-HMAC-SHA256 da senha (nunca a senha)"),
    Column("senha_salt", String(64), nullable=False, comment="Salt aleatório da senha (hex)"),
    Column("ativo", String(1), nullable=False, server_default="S", comment="S = ativo, N = desativado"),
    Column("tentativas_falhas", Integer, nullable=False, server_default="0",
           comment="Tentativas de login malsucedidas consecutivas"),
    Column("bloqueado_ate", DateTime, comment="Bloqueio temporário por excesso de tentativas"),
    Column("data_criacao", DateTime, nullable=False, comment="Data de criação do usuário"),
    CheckConstraint("perfil IN ('ADMIN','OPERADOR','LEITOR')", name="ck_usuario_perfil"),
    CheckConstraint("ativo IN ('S','N')", name="ck_usuario_ativo"),
    comment="Usuários do painel e seus perfis de acesso",
)

modelo_ml = Table(
    "modelo_ml", metadata,
    _id("id_modelo", "Identificador da versão do modelo"),
    Column("nome", String(60), nullable=False, comment="Nome do modelo"),
    Column("versao", String(20), nullable=False, comment="Versão (data/hora do treino)"),
    Column("algoritmo", String(60), nullable=False, comment="Algoritmo Scikit-learn"),
    Column("tarefa", String(15), nullable=False, comment="CLASSIFICACAO ou REGRESSAO"),
    Column("data_treino", DateTime, nullable=False, comment="Data/hora do treino"),
    _num("metrica_cv", 8, 4, "Métrica média na validação cruzada (acurácia ou RMSE)"),
    _num("metrica_teste", 8, 4, "Métrica no conjunto de teste"),
    Column("arquivo", String(200), nullable=False, comment="Caminho do artefato .joblib"),
    Column("hash_arquivo", String(64), nullable=False, comment="SHA-256 do artefato (detecta troca do modelo)"),
    UniqueConstraint("nome", "versao", name="uq_modelo_versao"),
    comment="Versões treinadas dos modelos preditivos",
)

previsao = Table(
    "previsao", metadata,
    _id("id_previsao", "Identificador da previsão"),
    Column("id_talhao", Integer, ForeignKey("talhao.id_talhao", name="fk_previsao_talhao"), nullable=False,
           comment="Talhão ao qual a previsão se refere"),
    Column("id_modelo", Integer, ForeignKey("modelo_ml.id_modelo", name="fk_previsao_modelo"), nullable=False,
           comment="Versão do modelo que gerou a previsão"),
    Column("data_hora_referencia", DateTime, nullable=False, comment="Instante das leituras usadas"),
    Column("horizonte_h", Integer, nullable=False, comment="Horizonte da previsão em horas"),
    Column("classe_prevista", String(10), nullable=False, comment="SECA, MODERADA ou UMIDA no horizonte"),
    _num("prob_seca", 5, 4, "Probabilidade estimada de solo seco no horizonte", nullable=False),
    _num("umidade_prevista", 5, 2, "Umidade estimada no horizonte (%) — regressor"),
    Column("recomendacao", String(12), nullable=False, comment="IRRIGAR ou NAO_IRRIGAR"),
    Column("decisao_regra_fase2", String(12), comment="Decisão que a regra fixa da Fase 2 tomaria"),
    Column("classe_real", String(10), comment="Classe observada no horizonte (preenchida depois)"),
    Column("acertou", String(1), comment="S/N: recomendação conferida com o observado"),
    Column("data_hora_geracao", DateTime, nullable=False, comment="Quando a previsão foi gerada"),
    _hash(),
    UniqueConstraint("id_talhao", "id_modelo", "data_hora_referencia", name="uq_previsao"),
    CheckConstraint("recomendacao IN ('IRRIGAR','NAO_IRRIGAR')", name="ck_previsao_recom"),
    comment="Previsões e recomendações do modelo por talhão e instante",
)

acionamento = Table(
    "acionamento_irrigacao", metadata,
    _id("id_acionamento", "Identificador do acionamento"),
    Column("id_bomba", Integer, ForeignKey("bomba.id_bomba", name="fk_acion_bomba"), nullable=False,
           comment="Bomba acionada"),
    Column("data_hora_inicio", DateTime, nullable=False, comment="Início do ciclo com bomba ligada"),
    Column("data_hora_fim", DateTime, nullable=False, comment="Fim do ciclo"),
    Column("origem", String(12), nullable=False, comment="REGRA_FASE2, MODELO ou MANUAL"),
    Column("id_previsao", Integer, ForeignKey("previsao.id_previsao", name="fk_acion_previsao"),
           comment="Previsão que motivou o acionamento (origem MODELO)"),
    _hash(),
    CheckConstraint("origem IN ('REGRA_FASE2','MODELO','MANUAL')", name="ck_acion_origem"),
    CheckConstraint("data_hora_fim > data_hora_inicio", name="ck_acion_periodo"),
    comment="Ciclos em que a bomba de irrigação ficou ligada",
)

tipo_ocorrencia = Table(
    "tipo_ocorrencia", metadata,
    _id("id_tipo_ocorrencia", "Identificador do tipo de ocorrência"),
    Column("nome", String(60), nullable=False, unique=True, comment="Nome do tipo (ex.: Praga - lagarta)"),
    Column("categoria", String(20), nullable=False, comment="PRAGA, DOENCA, CLIMA, NUTRICAO, OUTRO"),
    Column("descricao", String(200), comment="Como reconhecer no campo"),
    comment="Domínio dos tipos de ocorrência de campo",
)

ocorrencia = Table(
    "ocorrencia", metadata,
    _id("id_ocorrencia", "Identificador da ocorrência"),
    Column("id_talhao", Integer, ForeignKey("talhao.id_talhao", name="fk_ocorr_talhao"), nullable=False,
           comment="Talhão onde a ocorrência foi observada"),
    Column("id_tipo_ocorrencia", Integer, ForeignKey("tipo_ocorrencia.id_tipo_ocorrencia", name="fk_ocorr_tipo"),
           nullable=False, comment="Tipo da ocorrência"),
    Column("id_usuario", Integer, ForeignKey("usuario.id_usuario", name="fk_ocorr_usuario"), nullable=False,
           comment="Operador que registrou"),
    Column("data_hora_observacao", DateTime, nullable=False, comment="Quando foi observada no campo"),
    Column("gravidade", Integer, nullable=False, comment="1 Baixa, 2 Média, 3 Alta, 4 Crítica"),
    Column("origem", String(10), nullable=False, comment="RONDA ou CAMERA"),
    Column("observacao", String(500), comment="Descrição livre do operador"),
    Column("data_hora_registro", DateTime, nullable=False, comment="Quando foi registrada no sistema"),
    Column("data_hora_alteracao", DateTime, comment="Última alteração pelo painel"),
    _hash(),
    CheckConstraint("gravidade BETWEEN 1 AND 4", name="ck_ocorr_gravidade"),
    CheckConstraint("origem IN ('RONDA','CAMERA')", name="ck_ocorr_origem"),
    comment="Ocorrências de campo observadas nas rondas ou câmeras",
)

log_seguranca = Table(
    "log_seguranca", metadata,
    _id("id_log", "Identificador sequencial do evento"),
    Column("data_hora", DateTime, nullable=False, comment="Instante do evento"),
    Column("id_usuario", Integer, ForeignKey("usuario.id_usuario", name="fk_log_usuario"),
           comment="Usuário autenticado (nulo se login inválido)"),
    Column("login_informado", String(40), comment="Login digitado (mesmo se inexistente)"),
    Column("evento", String(30), nullable=False,
           comment="LOGIN_OK, LOGIN_FALHA, CONTA_BLOQUEADA, LOGOUT, OCORRENCIA_CRIADA, ..."),
    Column("detalhe", String(500), comment="Detalhes do evento"),
    Column("hash_anterior", String(64), nullable=False, comment="hash_registro do evento anterior (cadeia)"),
    Column("hash_registro", String(64), nullable=False, comment="HMAC do evento + hash_anterior"),
    comment="Trilha de auditoria encadeada por hash (append-only)",
)


@lru_cache(maxsize=1)
def engine() -> Engine:
    eng = create_engine(config.url_banco(), future=True, pool_pre_ping=True)
    return eng


def criar_esquema() -> None:
    metadata.create_all(engine())

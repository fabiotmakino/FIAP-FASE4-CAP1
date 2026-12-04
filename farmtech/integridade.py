"""Verificação de integridade dos registros por HMAC-SHA256.

Cada registro sensível (leitura, acionamento, ocorrência, previsão) recebe
na gravação um selo `hash_integridade = HMAC(chave, conteúdo_canônico)`.
A chave fica fora do banco e fora do código (variável de ambiente), então
quem altera um registro direto no banco não consegue recalcular o selo:
a divergência é detectada na verificação.
"""
from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from . import config
from .db import acionamento, engine, leitura, ocorrencia, previsao

# Campos que compõem o selo de cada tabela (a ordem importa).
CAMPOS_SELADOS = {
    "leitura": ("id_sensor", "data_hora", "valor", "status_qualidade"),
    "acionamento_irrigacao": ("id_acionamento", "id_bomba", "data_hora_inicio", "data_hora_fim", "origem",
                              "id_previsao"),
    "ocorrencia": ("id_ocorrencia", "id_talhao", "id_tipo_ocorrencia", "id_usuario", "data_hora_observacao",
                   "gravidade", "origem", "observacao", "data_hora_registro", "data_hora_alteracao"),
    "previsao": ("id_previsao", "id_talhao", "id_modelo", "data_hora_referencia", "horizonte_h",
                 "classe_prevista", "prob_seca", "umidade_prevista", "recomendacao", "decisao_regra_fase2",
                 "classe_real", "acertou", "data_hora_geracao"),
}
# Colunas NUMBER com casas decimais: sempre serializadas como decimal, porque o
# driver pode devolver 39.0 como int (SQLite) ou Decimal (Oracle).
CAMPOS_DECIMAIS = {"valor", "prob_seca", "umidade_prevista"}
TABELAS = {"leitura": leitura, "acionamento_irrigacao": acionamento, "ocorrencia": ocorrencia,
           "previsao": previsao}
PK = {"leitura": "id_leitura", "acionamento_irrigacao": "id_acionamento", "ocorrencia": "id_ocorrencia",
      "previsao": "id_previsao"}


def _canon(valor) -> str:
    """Representação estável entre Oracle e SQLite."""
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.replace(microsecond=0).isoformat(sep=" ")
    if isinstance(valor, float):
        return f"{valor:.4f}"
    if isinstance(valor, (int, str)):
        return str(valor)
    import numbers
    if isinstance(valor, numbers.Integral):          # numpy.int64
        return str(int(valor))
    if isinstance(valor, numbers.Number):            # Decimal / numpy.float64
        return f"{float(valor):.4f}"
    return str(valor)


def conteudo_canonico(tabela: str, registro: dict) -> str:
    partes = []
    for c in CAMPOS_SELADOS[tabela]:
        v = registro.get(c)
        if c in CAMPOS_DECIMAIS and v is not None:
            v = float(v)
        partes.append(f"{c}={_canon(v)}")
    return "|".join(partes)


def selar(tabela: str, registro: dict, chave: bytes | None = None) -> str:
    chave = chave or config.chave_integridade()
    msg = f"{tabela}::{conteudo_canonico(tabela, registro)}".encode("utf-8")
    return hmac.new(chave, msg, hashlib.sha256).hexdigest()


def confere(tabela: str, registro: dict, chave: bytes | None = None) -> bool:
    esperado = selar(tabela, registro, chave)
    return hmac.compare_digest(esperado, registro.get("hash_integridade") or "")


@dataclass
class ResultadoVerificacao:
    tabela: str
    total: int
    invalidos: list[int]

    @property
    def integro(self) -> bool:
        return not self.invalidos


def verificar_tabela(nome: str) -> ResultadoVerificacao:
    chave = config.chave_integridade()
    tab = TABELAS[nome]
    invalidos, total = [], 0
    with engine().connect() as con:
        for row in con.execute(select(tab)).mappings():
            total += 1
            if not confere(nome, dict(row), chave):
                invalidos.append(row[PK[nome]])
    return ResultadoVerificacao(nome, total, invalidos)


def verificar_tudo() -> list[ResultadoVerificacao]:
    return [verificar_tabela(n) for n in TABELAS]


def sha256_arquivo(caminho) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()

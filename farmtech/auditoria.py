"""Trilha de auditoria de segurança encadeada por hash.

Cada evento guarda o hash do evento anterior; o hash do próprio evento é um
HMAC sobre (hash_anterior + conteúdo). Apagar, inserir ou alterar uma linha
no meio da trilha quebra a cadeia a partir daquele ponto.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from sqlalchemy import insert, select

from . import config
from .db import engine, log_seguranca

GENESIS = "0" * 64


def _hash_evento(chave: bytes, anterior: str, data_hora: datetime, id_usuario, login, evento, detalhe) -> str:
    msg = "|".join([
        anterior, data_hora.replace(microsecond=0).isoformat(sep=" "),
        "" if id_usuario is None else str(id_usuario), login or "", evento, detalhe or "",
    ]).encode("utf-8")
    return hmac.new(chave, msg, hashlib.sha256).hexdigest()


def registrar(evento: str, detalhe: str = "", id_usuario: int | None = None,
              login: str | None = None, con=None, data_hora: datetime | None = None) -> None:
    """Grava um evento de segurança. Pode participar de uma transação existente."""
    chave = config.chave_integridade()
    agora = (data_hora or datetime.now()).replace(microsecond=0)
    detalhe = (detalhe or "")[:500]
    login = (login or "")[:40] or None

    def _grava(c):
        ultimo = c.execute(
            select(log_seguranca.c.hash_registro).order_by(log_seguranca.c.id_log.desc()).limit(1)
        ).scalar()
        anterior = ultimo or GENESIS
        c.execute(insert(log_seguranca).values(
            data_hora=agora, id_usuario=id_usuario, login_informado=login,
            evento=evento, detalhe=detalhe, hash_anterior=anterior,
            hash_registro=_hash_evento(chave, anterior, agora, id_usuario, login, evento, detalhe),
        ))

    if con is not None:
        _grava(con)
    else:
        with engine().begin() as c:
            _grava(c)


def verificar_cadeia() -> tuple[int, list[int]]:
    """Retorna (total de eventos, ids com quebra de cadeia ou HMAC inválido)."""
    chave = config.chave_integridade()
    anterior, problemas, total = GENESIS, [], 0
    with engine().connect() as c:
        rows = c.execute(select(log_seguranca).order_by(log_seguranca.c.id_log)).mappings()
        for r in rows:
            total += 1
            esperado = _hash_evento(chave, r["hash_anterior"], r["data_hora"], r["id_usuario"],
                                    r["login_informado"], r["evento"], r["detalhe"])
            if r["hash_anterior"] != anterior or not hmac.compare_digest(esperado, r["hash_registro"]):
                problemas.append(r["id_log"])
            anterior = r["hash_registro"]
    return total, problemas

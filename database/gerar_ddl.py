"""Gera, a partir de farmtech/db.py (fonte única):
  * database/ddl/farmtech_oracle.sql  — DDL Oracle com PK, FK, UNIQUE, CHECK e COMMENTs
    (importável no Oracle SQL Developer Data Modeler: File > Import > DDL File);
  * docs/dicionario_dados.md          — dicionário de dados.

Uso:  python database/gerar_ddl.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.dialects import oracle
from sqlalchemy.schema import CreateIndex, CreateTable

from farmtech.db import metadata

RAIZ = Path(__file__).resolve().parent.parent
oracle_dialeto = oracle.dialect()


def _number(sql: str) -> str:
    """NUMERIC é sinônimo ANSI; no Oracle usamos NUMBER explicitamente."""
    return re.sub(r"\bNUMERIC\(", "NUMBER(", sql).replace("INTEGER", "NUMBER(10)")


def tipo_oracle(col) -> str:
    return _number(col.type.compile(dialect=oracle_dialeto))


def ddl_oracle() -> str:
    partes = ["-- =============================================================",
              "-- FarmTech Solutions - Fase 4 - Modelo físico (Oracle 19c+)",
              "-- Gerado por database/gerar_ddl.py a partir de farmtech/db.py",
              "-- =============================================================", "",
              "-- Remoção em ordem reversa de dependência (ignore erros na 1a execução)"]
    for t in reversed(metadata.sorted_tables):
        partes.append(f"-- DROP TABLE {t.name.upper()} CASCADE CONSTRAINTS PURGE;")
    partes.append("")
    for t in metadata.sorted_tables:
        sql = _number(str(CreateTable(t).compile(dialect=oracle_dialeto)).strip())
        partes.append(sql + ";\n")
        for idx in t.indexes:
            partes.append(str(CreateIndex(idx).compile(dialect=oracle_dialeto)).strip() + ";")
        if t.comment:
            partes.append(f"COMMENT ON TABLE {t.name.upper()} IS '{t.comment.replace(chr(39), chr(39) * 2)}';")
        for c in t.columns:
            if c.comment:
                partes.append(f"COMMENT ON COLUMN {t.name.upper()}.{c.name.upper()} IS "
                              f"'{c.comment.replace(chr(39), chr(39) * 2)}';")
        partes.append("")
    # Índices de apoio às consultas do painel (FKs e filtros por período)
    partes += ["-- Índices de apoio às consultas do painel",
               "CREATE INDEX IX_LEITURA_DATA ON LEITURA (DATA_HORA);",
               "CREATE INDEX IX_OCORR_TALHAO_DATA ON OCORRENCIA (ID_TALHAO, DATA_HORA_OBSERVACAO);",
               "CREATE INDEX IX_PREVISAO_TALHAO_DATA ON PREVISAO (ID_TALHAO, DATA_HORA_REFERENCIA);",
               "CREATE INDEX IX_ACION_BOMBA_INICIO ON ACIONAMENTO_IRRIGACAO (ID_BOMBA, DATA_HORA_INICIO);",
               "",
               "-- Segurança no banco: o usuário da aplicação não pode apagar a trilha de auditoria.",
               "-- (Executar como dono do schema; FARMTECH_APP é o usuário usado pelo painel.)",
               "-- GRANT SELECT, INSERT ON LOG_SEGURANCA TO FARMTECH_APP;",
               "-- GRANT SELECT, INSERT, UPDATE ON OCORRENCIA TO FARMTECH_APP;",
               "-- GRANT SELECT ON LEITURA TO FARMTECH_APP;  -- leituras chegam só pelo coletor do ESP32", ""]
    return "\n".join(partes)


def restricoes(t, c) -> str:
    r = []
    if c.primary_key:
        r.append("PK")
    for fk in c.foreign_keys:
        r.append(f"FK → {fk.column.table.name.upper()}")
    if c.unique:
        r.append("UNIQUE")
    if not c.nullable and not c.primary_key:
        r.append("NOT NULL")
    if c.server_default is not None and hasattr(c.server_default, "arg"):
        r.append(f"DEFAULT '{c.server_default.arg}'")
    return ", ".join(r)


def dicionario() -> str:
    linhas = ["# Dicionário de dados — FarmTech Solutions (Fase 4)", "",
              "> Gerado automaticamente por `database/gerar_ddl.py` a partir de `farmtech/db.py`. "
              "Tipos no dialeto Oracle.", ""]
    for t in metadata.sorted_tables:
        linhas += [f"## {t.name.upper()}", "", f"_{t.comment}_", "",
                   "| Coluna | Tipo Oracle | Restrições | Descrição |", "|---|---|---|---|"]
        for c in t.columns:
            linhas.append(f"| {c.name.upper()} | {tipo_oracle(c)} | {restricoes(t, c)} | {c.comment or ''} |")
        extras = [con for con in t.constraints if con.__class__.__name__ in ("UniqueConstraint", "CheckConstraint")
                  and con.name]
        if extras:
            linhas.append("")
            for con in extras:
                if hasattr(con, "sqltext"):
                    linhas.append(f"- **{con.name.upper()}** (CHECK): `{con.sqltext}`")
                else:
                    linhas.append(f"- **{con.name.upper()}** (UNIQUE): "
                                  f"{', '.join(c.name.upper() for c in con.columns)}")
        linhas.append("")
    return "\n".join(linhas)


if __name__ == "__main__":
    (RAIZ / "database" / "ddl").mkdir(parents=True, exist_ok=True)
    (RAIZ / "database" / "ddl" / "farmtech_oracle.sql").write_text(ddl_oracle(), encoding="utf-8")
    (RAIZ / "docs" / "dicionario_dados.md").write_text(dicionario(), encoding="utf-8")
    print("Gerados: database/ddl/farmtech_oracle.sql e docs/dicionario_dados.md")

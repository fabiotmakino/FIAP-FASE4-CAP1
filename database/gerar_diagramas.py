"""Gera as imagens do MER (conceitual) e do DER/modelo lógico (tabelas, PK/FK) com Graphviz.

São uma prévia versionável dos diagramas: o artefato oficial é o projeto do
Oracle SQL Developer Data Modeler (database/data_modeler/), criado importando
database/ddl/farmtech_oracle.sql. Veja database/data_modeler/COMO_GERAR.md.

Uso:  python database/gerar_diagramas.py      (requer o executável `dot`)
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from farmtech.db import metadata

RAIZ = Path(__file__).resolve().parent.parent
OUT = RAIZ / "docs" / "img"
OUT.mkdir(parents=True, exist_ok=True)

GRUPO = {  # cor de cabeçalho por área do domínio
    "cultura": "#d9ead3", "talhao": "#d9ead3", "plantio": "#d9ead3",
    "tipo_sensor": "#cfe2f3", "sensor": "#cfe2f3", "leitura": "#cfe2f3",
    "bomba": "#c9e7f2", "acionamento_irrigacao": "#c9e7f2",
    "tipo_ocorrencia": "#fce5cd", "ocorrencia": "#fce5cd",
    "modelo_ml": "#e6dcf5", "previsao": "#e6dcf5",
    "usuario": "#eeeeee", "log_seguranca": "#eeeeee",
}


def tipo(c) -> str:
    from sqlalchemy.dialects import oracle
    t = c.type.compile(dialect=oracle.dialect())
    return (t.replace("NUMERIC", "NUMBER").replace("INTEGER", "NUMBER(10)").replace(" CHAR)", ")")
            .replace(", ", ","))


def logico() -> str:
    linhas = ['digraph G {', 'graph [rankdir=LR, splines=ortho, nodesep=0.5, ranksep=1.1, fontname="Helvetica",'
              ' label="FarmTech Solutions — Modelo lógico (DER)\\nPK = chave primária · FK = chave estrangeira · '
              'pé de galinha = lado N", labelloc=t, fontsize=18, bgcolor="white"];',
              'node [shape=plain, fontname="Helvetica", fontsize=10];',
              'edge [color="#555555", arrowsize=0.8, fontname="Helvetica", fontsize=9];']
    for t in metadata.sorted_tables:
        fks = {fk.parent.name for fk in t.foreign_keys}
        rows = [f'<tr><td colspan="3" bgcolor="{GRUPO.get(t.name, "#eeeeee")}"><b>{t.name.upper()}</b></td></tr>']
        for c in t.columns:
            chave = "PK" if c.primary_key else ("FK" if c.name in fks else "")
            nome = f"<b>{c.name}</b>" if c.primary_key else (f"<i>{c.name}</i>" if chave == "FK" else c.name)
            nn = "" if c.nullable or c.primary_key else " NN"
            rows.append(f'<tr><td align="left" port="{c.name}">{chave}</td><td align="left">{nome}</td>'
                        f'<td align="left"><font color="#666666">{tipo(c)}{nn}</font></td></tr>')
        linhas.append(f'{t.name} [label=<<table border="0" cellborder="1" cellspacing="0" cellpadding="3">'
                      f'{"".join(rows)}</table>>];')
    for t in metadata.sorted_tables:
        for fk in t.foreign_keys:
            pai = fk.column.table.name
            # lado pai: 1 (|) ; lado filho: N (crow) — opcional se a FK aceita nulo
            cauda = "teeodot" if fk.parent.nullable else "teetee"
            linhas.append(f'{pai} -> {t.name} [dir=both, arrowtail={cauda}, arrowhead=crowodot];')
    linhas.append("}")
    return "\n".join(linhas)


ENTIDADES = ["CULTURA", "TALHAO", "SENSOR", "TIPO_SENSOR", "LEITURA", "BOMBA", "ACIONAMENTO\\nIRRIGACAO",
             "OCORRENCIA", "TIPO_OCORRENCIA", "MODELO_ML", "PREVISAO", "USUARIO", "LOG_SEGURANCA"]
RELACOES = [  # (A, verbo, B, card A, card B)
    ("TALHAO", "é plantado com\\n(PLANTIO)", "CULTURA", "N", "N"),
    ("TALHAO", "possui", "SENSOR", "1", "N"),
    ("TIPO_SENSOR", "classifica", "SENSOR", "1", "N"),
    ("SENSOR", "gera", "LEITURA", "1", "N"),
    ("TALHAO", "é irrigado por", "BOMBA", "1", "N"),
    ("BOMBA", "realiza", "ACIONAMENTO\\nIRRIGACAO", "1", "N"),
    ("TALHAO", "registra", "OCORRENCIA", "1", "N"),
    ("TIPO_OCORRENCIA", "tipifica", "OCORRENCIA", "1", "N"),
    ("USUARIO", "reporta", "OCORRENCIA", "1", "N"),
    ("TALHAO", "recebe", "PREVISAO", "1", "N"),
    ("MODELO_ML", "emite", "PREVISAO", "1", "N"),
    ("PREVISAO", "motiva", "ACIONAMENTO\\nIRRIGACAO", "0..1", "N"),
    ("USUARIO", "origina", "LOG_SEGURANCA", "0..1", "N"),
]


def conceitual() -> str:
    linhas = ['graph G {', 'graph [layout=neato, overlap=false, sep="+18", splines=true, fontname="Helvetica",'
              ' label="FarmTech Solutions — MER conceitual (notação de Chen)", labelloc=t, fontsize=18];',
              'node [fontname="Helvetica", fontsize=11];', 'edge [fontname="Helvetica", fontsize=11, color="#555555"];']
    for e in ENTIDADES:
        nid = e.replace("\\n", "_")
        linhas.append(f'{nid} [shape=box, style="filled,rounded", fillcolor="#e8f0fe", label="{e}"];')
    for i, (a, verbo, b, ca, cb) in enumerate(RELACOES):
        aid, bid = a.replace("\\n", "_"), b.replace("\\n", "_")
        cor = "#fde2cf" if ca == "N" else "#fff7d6"
        linhas.append(f'r{i} [shape=diamond, style=filled, fillcolor="{cor}", label="{verbo}", fontsize=9];')
        linhas.append(f'{aid} -- r{i} [label="{ca}", len=1.4];')
        linhas.append(f'r{i} -- {bid} [label="{cb}", len=1.4];')
    linhas.append("}")
    return "\n".join(linhas)


def render(fonte: str, nome: str, motor: str = "dot") -> None:
    (OUT / f"{nome}.dot").write_text(fonte, encoding="utf-8")
    for fmt in ("png", "pdf"):
        subprocess.run([motor, f"-T{fmt}", "-Gdpi=130" if fmt == "png" else "-Gdpi=72", str(OUT / f"{nome}.dot"),
                        "-o", str(OUT / f"{nome}.{fmt}")], check=True)


if __name__ == "__main__":
    render(logico(), "der_modelo_logico")
    render(conceitual(), "mer_conceitual", motor="neato")
    print(f"Diagramas gerados em {OUT}")

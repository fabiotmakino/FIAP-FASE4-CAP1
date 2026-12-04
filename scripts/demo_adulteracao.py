"""Demonstração (para o vídeo/documento de segurança): adultera registros DIRETO no banco,
como faria um invasor com acesso ao SQL, e mostra a verificação detectando.

  python -m scripts.demo_adulteracao adulterar   # muda gravidade de 1 ocorrência e o valor de 1 leitura
  python -m scripts.verificar_integridade        # -> acusa os ids adulterados
  python -m scripts.demo_adulteracao restaurar   # desfaz a adulteração (valores guardados em data/)

O UPDATE abaixo NÃO recalcula o hash_integridade — o invasor não tem a chave HMAC.
"""
from __future__ import annotations

import json
import sys

from sqlalchemy import select, text

from farmtech import config
from farmtech.db import engine, leitura, ocorrencia

BACKUP = config.RAIZ / "data" / "demo_adulteracao_backup.json"


def adulterar() -> None:
    with engine().begin() as c:
        oc = c.execute(select(ocorrencia.c.id_ocorrencia, ocorrencia.c.gravidade, ocorrencia.c.observacao)
                       .where(ocorrencia.c.gravidade >= 3).order_by(ocorrencia.c.id_ocorrencia).limit(1)).first()
        le = c.execute(select(leitura.c.id_leitura, leitura.c.valor).where(leitura.c.status_qualidade == "OK")
                       .order_by(leitura.c.id_leitura.desc()).limit(1)).first()
        # "Invasor" esconde uma praga grave e falsifica uma leitura de umidade
        c.execute(text("UPDATE ocorrencia SET gravidade = 1, observacao = 'Sem problemas' "
                       "WHERE id_ocorrencia = :i"), {"i": oc.id_ocorrencia})
        c.execute(text("UPDATE leitura SET valor = 88 WHERE id_leitura = :i"), {"i": le.id_leitura})
    BACKUP.write_text(json.dumps({"ocorrencia": [oc.id_ocorrencia, oc.gravidade, oc.observacao],
                                  "leitura": [le.id_leitura, le.valor]}), encoding="utf-8")
    print(f"Ocorrência {oc.id_ocorrencia}: gravidade {oc.gravidade} -> 1 (observação trocada)")
    print(f"Leitura {le.id_leitura}: valor {le.valor} -> 88")
    print("Agora rode: python -m scripts.verificar_integridade")


def restaurar() -> None:
    b = json.loads(BACKUP.read_text(encoding="utf-8"))
    with engine().begin() as c:
        i, g, o = b["ocorrencia"]
        c.execute(text("UPDATE ocorrencia SET gravidade = :g, observacao = :o WHERE id_ocorrencia = :i"),
                  {"g": g, "o": o, "i": i})
        i, v = b["leitura"]
        c.execute(text("UPDATE leitura SET valor = :v WHERE id_leitura = :i"), {"v": v, "i": i})
    BACKUP.unlink()
    print("Valores originais restaurados — os selos voltam a conferir.")


if __name__ == "__main__":
    {"adulterar": adulterar, "restaurar": restaurar}[sys.argv[1] if len(sys.argv) > 1 else "adulterar"]()

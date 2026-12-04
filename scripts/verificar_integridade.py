"""Verifica a integridade de todos os registros selados, da trilha de auditoria e dos modelos.

Uso:  python -m scripts.verificar_integridade
Código de saída 0 = íntegro, 1 = divergência encontrada (útil em agendamentos/CI).
"""
from __future__ import annotations

import sys

from farmtech import auditoria, config, integridade, repositorio


def main() -> int:
    ok = True
    print("== Registros selados (HMAC-SHA256) ==")
    for r in integridade.verificar_tudo():
        estado = "OK" if r.integro else f"ADULTERADO -> ids {r.invalidos[:20]}"
        ok &= r.integro
        print(f"  {r.tabela:24s} {r.total:7d} registros  {estado}")

    print("== Trilha de auditoria (cadeia de hash) ==")
    total, problemas = auditoria.verificar_cadeia()
    ok &= not problemas
    print(f"  log_seguranca            {total:7d} eventos    "
          f"{'OK' if not problemas else f'CADEIA QUEBRADA a partir do id {problemas[0]}'}")

    print("== Artefatos do modelo (SHA-256 x MODELO_ML) ==")
    for tarefa, arq in (("CLASSIFICACAO", config.ARQUIVO_CLASSIFICADOR), ("REGRESSAO", config.ARQUIVO_REGRESSOR)):
        reg = repositorio.modelo_mais_recente(tarefa)
        bate = reg is not None and arq.exists() and integridade.sha256_arquivo(arq) == reg["hash_arquivo"]
        ok &= bate
        print(f"  {arq.name:32s} {'OK' if bate else 'DIVERGENTE'}")

    print("\nRESULTADO:", "ÍNTEGRO" if ok else "FORAM DETECTADAS ALTERAÇÕES INDEVIDAS")
    if not ok:
        auditoria.registrar("INTEGRIDADE_VIOLADA", "verificação via linha de comando encontrou divergências")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

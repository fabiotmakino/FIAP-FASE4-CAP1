"""Cria um usuário do painel. A senha é digitada (getpass) e nunca aparece no terminal.

Uso:
  python -m scripts.criar_usuario --login gestor --nome "Maria Gestora" --perfil ADMIN
  python -m scripts.criar_usuario --login op1 --nome "João Operador" --perfil OPERADOR

Para automação (CI/demonstração) a senha pode vir de uma variável de ambiente:
  python -m scripts.criar_usuario ... --senha-env FARMTECH_ADMIN_PASSWORD
"""
from __future__ import annotations

import argparse
import getpass
import os

from farmtech.auth import PERFIS, criar_usuario, validar_forca


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", required=True)
    ap.add_argument("--nome", required=True)
    ap.add_argument("--perfil", required=True, choices=PERFIS, type=str.upper)
    ap.add_argument("--senha-env", help="nome da variável de ambiente que contém a senha")
    a = ap.parse_args()

    if a.senha_env:
        senha = os.getenv(a.senha_env)
        if not senha:
            raise SystemExit(f"Variável {a.senha_env} não definida.")
    else:
        while True:
            senha = getpass.getpass("Senha: ")
            if prob := validar_forca(senha):
                print("Senha fraca:", ", ".join(prob))
                continue
            if senha != getpass.getpass("Confirme a senha: "):
                print("As senhas não conferem.")
                continue
            break
    novo = criar_usuario(a.login, a.nome, a.perfil, senha)
    print(f"Usuário '{a.login}' ({a.perfil}) criado com id {novo}.")


if __name__ == "__main__":
    main()

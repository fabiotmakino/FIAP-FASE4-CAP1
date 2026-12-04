"""Prepara um ambiente completo de demonstração em um passo.

1. cria o esquema e os dados de referência;
2. cria os usuários admin / operador / leitor com as senhas das variáveis
   FARMTECH_ADMIN_PASSWORD, FARMTECH_OPERADOR_PASSWORD e FARMTECH_LEITOR_PASSWORD;
3. gera o histórico simulado da Fase 3 (se o banco ainda não tiver leituras).

Uso:  python -m scripts.setup_demo
Depois: python ml/treinar_modelo.py && python -m scripts.gerar_previsoes && streamlit run dashboard/app.py
"""
from __future__ import annotations

import os

from sqlalchemy import select

from farmtech.auth import criar_usuario
from farmtech.db import engine, usuario
from scripts import gerar_historico, inicializar_banco

USUARIOS = [("admin", "Gestor FarmTech", "ADMIN", "FARMTECH_ADMIN_PASSWORD"),
            ("operador", "Operador de Campo", "OPERADOR", "FARMTECH_OPERADOR_PASSWORD"),
            ("leitor", "Consultor (somente leitura)", "LEITOR", "FARMTECH_LEITOR_PASSWORD")]


def main() -> None:
    inicializar_banco.main()
    with engine().connect() as c:
        existentes = set(c.execute(select(usuario.c.login)).scalars())
    for login, nome, perfil, var in USUARIOS:
        if login in existentes:
            continue
        senha = os.getenv(var)
        if not senha:
            print(f"[aviso] {var} vazia: usuário '{login}' não criado (use scripts.criar_usuario).")
            continue
        criar_usuario(login, nome, perfil, senha)
        print(f"Usuário '{login}' ({perfil}) criado.")
        existentes.add(login)
    autor = "operador" if "operador" in existentes else None
    gerar_historico.main(login_operador=autor)


if __name__ == "__main__":
    main()

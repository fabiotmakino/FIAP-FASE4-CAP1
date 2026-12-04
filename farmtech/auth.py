"""Autenticação simples do painel.

* Senhas guardadas como PBKDF2-HMAC-SHA256 com salt aleatório por usuário.
* Bloqueio temporário após N tentativas falhas (força bruta).
* Toda tentativa (sucesso, falha, bloqueio) vai para a trilha de auditoria.
* Mensagem de erro genérica: não revela se o login existe.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import insert, select, update

from . import auditoria, config
from .db import engine, usuario

PERFIS = ("ADMIN", "OPERADOR", "LEITOR")
PERMISSOES = {
    "ADMIN": {"ver", "registrar_ocorrencia", "editar_ocorrencia", "gerar_previsao", "seguranca"},
    "OPERADOR": {"ver", "registrar_ocorrencia", "editar_ocorrencia", "gerar_previsao"},
    "LEITOR": {"ver"},
}
MSG_GENERICA = "Usuário ou senha inválidos."


@dataclass
class Usuario:
    id: int
    login: str
    nome: str
    perfil: str

    def pode(self, acao: str) -> bool:
        return acao in PERMISSOES.get(self.perfil, set())


def hash_senha(senha: str, salt_hex: str | None = None) -> tuple[str, str]:
    salt_hex = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt_hex), config.PBKDF2_ITERACOES)
    return dk.hex(), salt_hex


def validar_forca(senha: str) -> list[str]:
    problemas = []
    if len(senha) < 10:
        problemas.append("mínimo de 10 caracteres")
    if not any(c.isdigit() for c in senha):
        problemas.append("ao menos um número")
    if not any(c.isalpha() for c in senha):
        problemas.append("ao menos uma letra")
    return problemas


def criar_usuario(login: str, nome: str, perfil: str, senha: str) -> int:
    perfil = perfil.upper()
    if perfil not in PERFIS:
        raise ValueError(f"Perfil inválido: {perfil}")
    if prob := validar_forca(senha):
        raise ValueError("Senha fraca: " + ", ".join(prob))
    h, salt = hash_senha(senha)
    with engine().begin() as con:
        res = con.execute(insert(usuario).values(
            login=login, nome=nome, perfil=perfil, senha_hash=h, senha_salt=salt, ativo="S",
            tentativas_falhas=0, data_criacao=datetime.now().replace(microsecond=0),
        ).returning(usuario.c.id_usuario))
        novo_id = res.scalar_one()
        auditoria.registrar("USUARIO_CRIADO", f"login={login} perfil={perfil}", login=login, con=con)
    return novo_id


def autenticar(login: str, senha: str) -> tuple[Usuario | None, str]:
    """Retorna (usuário, mensagem). Usuário None = acesso negado."""
    login = (login or "").strip()[:40]
    agora = datetime.now().replace(microsecond=0)
    with engine().begin() as con:
        row = con.execute(select(usuario).where(usuario.c.login == login)).mappings().first()

        if row is None or row["ativo"] != "S":
            hash_senha(senha or "x")       # tempo constante: não revela se o login existe
            auditoria.registrar("LOGIN_FALHA", "usuário inexistente ou inativo", login=login, con=con)
            return None, MSG_GENERICA

        if row["bloqueado_ate"] and row["bloqueado_ate"] > agora:
            auditoria.registrar("LOGIN_BLOQUEADO", f"tentativa durante bloqueio até {row['bloqueado_ate']}",
                                id_usuario=row["id_usuario"], login=login, con=con)
            return None, f"Conta temporariamente bloqueada. Tente após {row['bloqueado_ate']:%H:%M}."

        calculado, _ = hash_senha(senha or "", row["senha_salt"])
        if hmac.compare_digest(calculado, row["senha_hash"]):
            con.execute(update(usuario).where(usuario.c.id_usuario == row["id_usuario"])
                        .values(tentativas_falhas=0, bloqueado_ate=None))
            auditoria.registrar("LOGIN_OK", "", id_usuario=row["id_usuario"], login=login, con=con)
            return Usuario(row["id_usuario"], row["login"], row["nome"], row["perfil"]), "ok"

        falhas = (row["tentativas_falhas"] or 0) + 1
        valores = {"tentativas_falhas": falhas}
        if falhas >= config.MAX_TENTATIVAS_LOGIN:
            valores["bloqueado_ate"] = agora + timedelta(minutes=config.MINUTOS_BLOQUEIO)
            valores["tentativas_falhas"] = 0
            auditoria.registrar("CONTA_BLOQUEADA", f"{falhas} falhas consecutivas; bloqueio de "
                                f"{config.MINUTOS_BLOQUEIO} min", id_usuario=row["id_usuario"], login=login, con=con)
        else:
            auditoria.registrar("LOGIN_FALHA", f"senha incorreta ({falhas}/{config.MAX_TENTATIVAS_LOGIN})",
                                id_usuario=row["id_usuario"], login=login, con=con)
        con.execute(update(usuario).where(usuario.c.id_usuario == row["id_usuario"]).values(**valores))
        return None, MSG_GENERICA

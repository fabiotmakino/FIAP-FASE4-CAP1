"""Configuração central da FarmTech Solutions — Fase 4.

Nenhuma credencial fica no código: tudo vem de variáveis de ambiente,
carregadas opcionalmente de um arquivo `.env` (ignorado pelo Git).
Veja `.env.example` para a lista documentada de variáveis.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


class ConfigError(RuntimeError):
    """Configuração obrigatória ausente ou inválida."""


def _obrigatoria(nome: str) -> str:
    valor = os.getenv(nome)
    if not valor:
        raise ConfigError(
            f"Variável de ambiente '{nome}' não definida. "
            "Copie .env.example para .env e preencha os valores."
        )
    return valor


# ---------------------------------------------------------------- banco
DB_BACKEND = os.getenv("DB_BACKEND", "sqlite").lower()   # oracle | sqlite
SQLITE_PATH = Path(os.getenv("SQLITE_PATH", RAIZ / "data" / "farmtech.db"))


def url_banco() -> str:
    """Monta a URL de conexão sem nunca registrar a senha em log."""
    if DB_BACKEND == "oracle":
        usuario = _obrigatoria("ORACLE_USER")
        senha = _obrigatoria("ORACLE_PASSWORD")
        dsn = _obrigatoria("ORACLE_DSN")          # ex.: oracle.fiap.com.br:1521/ORCL
        from urllib.parse import quote_plus
        return f"oracle+oracledb://{quote_plus(usuario)}:{quote_plus(senha)}@{dsn}"
    if DB_BACKEND == "sqlite":
        SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{SQLITE_PATH}"
    raise ConfigError(f"DB_BACKEND inválido: {DB_BACKEND!r} (use 'oracle' ou 'sqlite').")


# ------------------------------------------------------------ segurança
def chave_integridade() -> bytes:
    """Chave secreta do HMAC que sela os registros. Mínimo de 32 caracteres."""
    chave = _obrigatoria("FARMTECH_INTEGRITY_KEY")
    if len(chave) < 32:
        raise ConfigError("FARMTECH_INTEGRITY_KEY deve ter pelo menos 32 caracteres.")
    return chave.encode("utf-8")


MAX_TENTATIVAS_LOGIN = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
MINUTOS_BLOQUEIO = int(os.getenv("LOCKOUT_MINUTES", "15"))
MINUTOS_SESSAO = int(os.getenv("SESSION_TIMEOUT_MINUTES", "30"))
PBKDF2_ITERACOES = int(os.getenv("PBKDF2_ITERATIONS", "310000"))

# ------------------------------------------------------------- modelo ML
DIR_MODELOS = RAIZ / "ml" / "modelos"
DIR_RELATORIOS = RAIZ / "ml" / "relatorios"
ARQUIVO_CLASSIFICADOR = DIR_MODELOS / "classificador_irrigacao.joblib"
ARQUIVO_REGRESSOR = DIR_MODELOS / "regressor_umidade.joblib"

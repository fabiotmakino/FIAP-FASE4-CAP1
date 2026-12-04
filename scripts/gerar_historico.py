"""Gera um histórico realista no formato da Fase 3 (leituras + acionamentos + ocorrências).

Use este script apenas se o grupo ainda não tiver o histórico da Fase 3 no banco
— ou para demonstração local. Se já houver dados reais, pule esta etapa:
treino e painel leem o que estiver nas tabelas LEITURA e ACIONAMENTO_IRRIGACAO.

Simulação (ciclo horário, 01/07 a 30/11/2026, três talhões):
  * umidade cai com evapotranspiração (pico ao meio-dia, maior no fim do inverno
    e na primavera), sobe com chuva e com a bomba;
  * pH, P e K variam lentamente, com adubações e episódios de deriva do sensor;
  * a bomba obedece à REGRA FIXA DA FASE 2 (o que de fato rodava no ESP32);
  * ~1,5% de leituras ausentes e ~0,5% fora de faixa, como no campo.

Uso:  python -m scripts.gerar_historico [--seed 42] [--operador LOGIN]
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta

import numpy as np
from sqlalchemy import func, insert, select

from farmtech import integridade, repositorio
from farmtech.db import (acionamento, bomba, engine, leitura, ocorrencia, sensor, talhao, tipo_ocorrencia,
                         tipo_sensor, usuario)
from farmtech.regras import regra_fase2

INICIO = datetime(2026, 7, 1)
FIM = datetime(2026, 11, 30, 23)

PARAM = {  # evaporação base (%/h no pico), ganho da bomba (%/h), pH base, retenção
    "T1": dict(evap=2.75, ganho=5.0, ph=6.3, drenagem=0.12),
    "T2": dict(evap=2.30, ganho=5.5, ph=5.9, drenagem=0.08),
    "T3": dict(evap=1.80, ganho=6.0, ph=5.6, drenagem=0.05),
}
CHUVA_DIA = {7: 0.05, 8: 0.06, 9: 0.12, 10: 0.22, 11: 0.32}
SAZONAL = {7: 0.80, 8: 0.92, 9: 1.08, 10: 1.18, 11: 1.22}


def simular_talhao(cod: str, rng: np.random.Generator):
    p = PARAM[cod]
    horas = int((FIM - INICIO).total_seconds() // 3600) + 1
    ts = [INICIO + timedelta(hours=i) for i in range(horas)]

    u = 60.0
    ph = p["ph"]
    fos, pot = rng.uniform(16, 22), rng.uniform(95, 120)
    deriva_ph, deriva_fim = 0.0, -1
    chuva_restante = []
    linhas, bomba_on = [], []

    for i, t in enumerate(ts):
        m, h = t.month, t.hour
        # --- eventos diários
        if h == 0:
            if rng.random() < CHUVA_DIA[m]:
                total = rng.uniform(8, 35)
                ini = rng.integers(0, 20)
                dur = rng.integers(2, 5)
                chuva_restante = [(ini + k, total / dur) for k in range(dur)]
            if rng.random() < 0.008:                       # adubação
                fos += rng.uniform(8, 14)
                pot += rng.uniform(40, 70)
            if deriva_fim < i and rng.random() < 0.02:     # deriva do sensor de pH (LDR)
                deriva_ph = rng.choice([-1.2, 1.3])
                deriva_fim = i + int(rng.integers(48, 120))
        if i > deriva_fim:
            deriva_ph = 0.0

        # --- leituras medidas no início do ciclo
        u_med = u + rng.normal(0, 0.8)
        ph = float(np.clip(ph + rng.normal(0, 0.01) + 0.002 * (p["ph"] - ph), 4.5, 8.0))
        ph_med = ph + deriva_ph + rng.normal(0, 0.06)
        fos = max(0.0, fos - rng.uniform(0.0, 0.006))
        pot = max(0.0, pot - rng.uniform(0.0, 0.03))
        fos_med, pot_med = fos + rng.normal(0, 0.4), pot + rng.normal(0, 1.5)

        liga = bool(regra_fase2(u_med, ph_med, fos_med, pot_med))
        bomba_on.append(liga)
        linhas.append((t, u_med, ph_med, fos_med, pot_med))

        # --- dinâmica até o próximo ciclo
        luz = max(0.0, np.sin(np.pi * (h - 6) / 13)) if 6 <= h <= 19 else 0.0
        evap = p["evap"] * SAZONAL[m] * (0.18 + 0.95 * luz) * (0.6 + 0.4 * u / 60)
        ganho = p["ganho"] * (1 - u / 110) if liga else 0.0
        chuva = sum(v for hh, v in chuva_restante if hh == h)
        drenagem = p["drenagem"] * max(0.0, u - 70)
        u = float(np.clip(u - evap + ganho + chuva - drenagem + rng.normal(0, 0.25), 8, 97))
    return linhas, bomba_on


def main(seed: int = 42, login_operador: str | None = None) -> None:
    rng = np.random.default_rng(seed)
    with engine().connect() as c:
        if c.execute(select(func.count()).select_from(leitura)).scalar():
            print("Já existem leituras no banco — histórico não será gerado novamente.")
            return
        talhoes = dict(c.execute(select(talhao.c.codigo, talhao.c.id_talhao)).all())
        sensores = {(r.codigo_t, r.grandeza): r.id_sensor for r in c.execute(
            select(talhao.c.codigo.label("codigo_t"), tipo_sensor.c.grandeza, sensor.c.id_sensor)
            .select_from(sensor.join(talhao, talhao.c.id_talhao == sensor.c.id_talhao)
                         .join(tipo_sensor, tipo_sensor.c.id_tipo_sensor == sensor.c.id_tipo_sensor)))}
        bombas = dict(c.execute(select(talhao.c.codigo, bomba.c.id_bomba)
                                .select_from(bomba.join(talhao, talhao.c.id_talhao == bomba.c.id_talhao))).all())
        q = select(usuario.c.id_usuario, usuario.c.login).order_by(usuario.c.id_usuario)
        if login_operador:
            q = q.where(usuario.c.login == login_operador)
        operador = c.execute(q.where(usuario.c.perfil.in_(["OPERADOR", "ADMIN"]))).first()
    if operador is None:
        raise SystemExit("Crie antes um usuário OPERADOR/ADMIN (python -m scripts.criar_usuario).")

    faixas = repositorio.faixas_sensores()
    lote_leituras, lote_acion = [], []
    for cod in talhoes:
        linhas, bomba_on = simular_talhao(cod, rng)
        for t, *vals in linhas:
            for grandeza, v in zip(("UMIDADE", "PH", "FOSFORO", "POTASSIO"), vals):
                r = rng.random()
                if r < 0.015:
                    v = None
                elif r < 0.020:
                    v = {"UMIDADE": rng.choice([-3.0, 150.0, 999.0]), "PH": rng.choice([-1.0, 15.2]),
                         "FOSFORO": 250.0, "POTASSIO": -10.0}[grandeza]
                v = None if v is None else round(float(v), 2)
                lo, hi = faixas[grandeza]
                status = "AUSENTE" if v is None else ("FORA_FAIXA" if not lo <= v <= hi else "OK")
                reg = dict(id_sensor=sensores[(cod, grandeza)], data_hora=t, valor=v, status_qualidade=status)
                reg["hash_integridade"] = integridade.selar("leitura", reg)
                lote_leituras.append(reg)
        # agrupa horas consecutivas de bomba ligada em um acionamento
        ini = None
        for (t, *_), on in zip(linhas + [(FIM + timedelta(hours=1),)], bomba_on + [False]):
            if on and ini is None:
                ini = t
            elif not on and ini is not None:
                lote_acion.append(dict(id_bomba=bombas[cod], data_hora_inicio=ini, data_hora_fim=t,
                                       origem="REGRA_FASE2", id_previsao=None))
                ini = None

    with engine().begin() as c:
        for i in range(0, len(lote_leituras), 5000):
            c.execute(insert(leitura), lote_leituras[i:i + 5000])
        for reg in lote_acion:
            novo = c.execute(insert(acionamento).values(**reg).returning(acionamento.c.id_acionamento)).scalar_one()
            reg["id_acionamento"] = novo
            c.execute(acionamento.update().where(acionamento.c.id_acionamento == novo)
                      .values(hash_integridade=integridade.selar("acionamento_irrigacao", reg)))
        n_oc = gerar_ocorrencias(c, rng, talhoes, operador)
    print(f"Leituras: {len(lote_leituras)} | acionamentos: {len(lote_acion)} | ocorrências: {n_oc}")


def gerar_ocorrencias(c, rng, talhoes, operador) -> int:
    tipos = dict(c.execute(select(tipo_ocorrencia.c.nome, tipo_ocorrencia.c.id_tipo_ocorrencia)).all())
    eventos = []
    # Geadas: noites frias de julho/agosto atingem vários talhões
    for dia in (datetime(2026, 7, 9), datetime(2026, 7, 23), datetime(2026, 8, 6), datetime(2026, 8, 14)):
        for cod in rng.choice(list(talhoes), size=int(rng.integers(1, 4)), replace=False):
            eventos.append((cod, "Queimadura por geada", dia + timedelta(hours=int(rng.integers(7, 10))),
                            int(rng.integers(2, 5)), "RONDA",
                            "Folhas do terço superior queimadas após madrugada abaixo de 2 °C."))
    pragas = [("T1", "Praga - lagarta", (9, 11), 9), ("T1", "Praga - percevejo", (10, 11), 5),
              ("T1", "Doença - ferrugem", (10, 11), 4), ("T2", "Praga - cigarrinha", (8, 11), 7),
              ("T2", "Praga - lagarta", (9, 11), 5), ("T3", "Praga - broca-do-café", (9, 11), 6),
              ("T3", "Deficiência nutricional", (7, 11), 3), ("T1", "Estresse hídrico visual", (8, 10), 3),
              ("T2", "Estresse hídrico visual", (8, 10), 2)]
    obs = {"Praga - lagarta": "Lagartas no dossel; desfolha estimada de 10-15%.",
           "Praga - percevejo": "Percevejos nas vagens, contagem acima do nível de ação no pano de batida.",
           "Praga - cigarrinha": "Cigarrinhas no cartucho; sintomas iniciais de enfezamento.",
           "Praga - broca-do-café": "Frutos broqueados na amostragem de 100 frutos.",
           "Doença - ferrugem": "Pústulas na face inferior das folhas do baixeiro.",
           "Deficiência nutricional": "Clorose nas folhas velhas; sugerida análise foliar.",
           "Estresse hídrico visual": "Murcha às 14h, recupera no fim da tarde."}
    for cod, tipo, (m0, m1), n in pragas:
        for _ in range(n):
            d = datetime(2026, int(rng.integers(m0, m1 + 1)), int(rng.integers(1, 29)), int(rng.integers(7, 18)),
                         int(rng.choice([0, 15, 30, 45])))
            eventos.append((cod, tipo, d, int(rng.choice([1, 2, 2, 3, 3, 4])),
                            str(rng.choice(["RONDA", "RONDA", "CAMERA"])), obs[tipo]))
    for cod, tipo, d, grav, origem, texto in sorted(eventos, key=lambda e: e[2]):
        repositorio.criar_ocorrencia(talhoes[cod], tipos[tipo], operador.id_usuario, d, grav, origem, texto,
                                     login=operador.login, con=c)
    return len(eventos)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--operador", default=None, help="login que constará como autor das ocorrências")
    a = ap.parse_args()
    main(a.seed, a.operador)

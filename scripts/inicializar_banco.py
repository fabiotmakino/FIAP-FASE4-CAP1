"""Cria as tabelas e carrega os dados de referência (culturas, talhões, sensores...).

Uso:  python -m scripts.inicializar_banco
Funciona com DB_BACKEND=oracle ou sqlite (definido no .env).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, insert, select

from farmtech import config
from farmtech.db import (bomba, criar_esquema, cultura, engine, plantio, sensor, talhao, tipo_ocorrencia,
                         tipo_sensor)

CULTURAS = [
    dict(nome="Soja", nome_cientifico="Glycine max", umidade_min_ideal=45, umidade_max_ideal=70,
         ph_min_ideal=5.8, ph_max_ideal=7.0),
    dict(nome="Milho", nome_cientifico="Zea mays", umidade_min_ideal=45, umidade_max_ideal=70,
         ph_min_ideal=5.5, ph_max_ideal=7.0),
    dict(nome="Café", nome_cientifico="Coffea arabica", umidade_min_ideal=50, umidade_max_ideal=75,
         ph_min_ideal=5.0, ph_max_ideal=6.5),
]
TALHOES = [
    dict(codigo="T1", nome="Talhão Norte - Soja", area_ha=12.5, tipo_solo="arenoso", latitude=-22.7253,
         longitude=-47.6492),
    dict(codigo="T2", nome="Talhão Central - Milho", area_ha=8.0, tipo_solo="misto", latitude=-22.7281,
         longitude=-47.6455),
    dict(codigo="T3", nome="Talhão Sul - Café", area_ha=5.2, tipo_solo="argiloso", latitude=-22.7310,
         longitude=-47.6431),
]
TIPOS_SENSOR = [
    dict(grandeza="UMIDADE", descricao="Umidade do solo (DHT22 na Fase 2)", unidade="%",
         valor_min_valido=0, valor_max_valido=100),
    dict(grandeza="PH", descricao="pH do solo (LDR simulando sensor de pH)", unidade="pH",
         valor_min_valido=0, valor_max_valido=14),
    dict(grandeza="FOSFORO", descricao="Teor de fósforo (P)", unidade="mg/dm3",
         valor_min_valido=0, valor_max_valido=200),
    dict(grandeza="POTASSIO", descricao="Teor de potássio (K)", unidade="mg/dm3",
         valor_min_valido=0, valor_max_valido=600),
]
MODELOS_SENSOR = {"UMIDADE": "DHT22", "PH": "LDR", "FOSFORO": "Botão/NPK", "POTASSIO": "Botão/NPK"}
SIGLA = {"UMIDADE": "UMID", "PH": "PH", "FOSFORO": "P", "POTASSIO": "K"}
TIPOS_OCORRENCIA = [
    ("Praga - lagarta", "PRAGA", "Folhas raspadas ou perfuradas, lagartas visíveis no dossel."),
    ("Praga - percevejo", "PRAGA", "Grãos chochos, vagens deformadas, insetos sugadores nas vagens."),
    ("Praga - broca-do-café", "PRAGA", "Furos na coroa dos frutos do café."),
    ("Praga - cigarrinha", "PRAGA", "Enfezamento e listras cloróticas no milho."),
    ("Doença - ferrugem", "DOENCA", "Pústulas marrons/alaranjadas na face inferior das folhas."),
    ("Queimadura por geada", "CLIMA", "Folhas escurecidas e necrosadas após noite de geada."),
    ("Estresse hídrico visual", "CLIMA", "Murcha e enrolamento de folhas nas horas quentes."),
    ("Deficiência nutricional", "NUTRICAO", "Clorose ou arroxeamento típicos de falta de N/P/K."),
    ("Outro", "OUTRO", "Ocorrência não categorizada; detalhar na observação."),
]


def main() -> None:
    print(f"Backend: {config.DB_BACKEND}")
    criar_esquema()
    with engine().begin() as c:
        if c.execute(select(func.count()).select_from(talhao)).scalar():
            print("Dados de referência já existem — nada a fazer.")
            return
        c.execute(insert(cultura), CULTURAS)
        c.execute(insert(talhao), TALHOES)
        c.execute(insert(tipo_sensor), TIPOS_SENSOR)
        c.execute(insert(tipo_ocorrencia), [dict(nome=n, categoria=cat, descricao=d)
                                            for n, cat, d in TIPOS_OCORRENCIA])
        ids_t = dict(c.execute(select(talhao.c.codigo, talhao.c.id_talhao)).all())
        ids_c = dict(c.execute(select(cultura.c.nome, cultura.c.id_cultura)).all())
        ids_ts = dict(c.execute(select(tipo_sensor.c.grandeza, tipo_sensor.c.id_tipo_sensor)).all())
        inst = datetime(2026, 6, 15)
        c.execute(insert(plantio), [
            dict(id_talhao=ids_t["T1"], id_cultura=ids_c["Soja"], data_plantio=datetime(2026, 6, 20),
                 data_colheita_prevista=datetime(2027, 1, 30)),
            dict(id_talhao=ids_t["T2"], id_cultura=ids_c["Milho"], data_plantio=datetime(2026, 6, 25),
                 data_colheita_prevista=datetime(2026, 12, 20)),
            dict(id_talhao=ids_t["T3"], id_cultura=ids_c["Café"], data_plantio=datetime(2021, 11, 10), data_colheita_prevista=None),
        ])
        c.execute(insert(sensor), [
            dict(codigo=f"{t}-{SIGLA[g]}", id_talhao=ids_t[t], id_tipo_sensor=ids_ts[g], modelo=MODELOS_SENSOR[g],
                 data_instalacao=inst, ativo="S")
            for t in ids_t for g in ids_ts])
        c.execute(insert(bomba), [dict(codigo=f"{t}-BOMBA", id_talhao=ids_t[t], vazao_lh=v)
                                  for t, v in zip(ids_t, (1800, 1500, 900))])
    print("Esquema criado e dados de referência carregados.")


if __name__ == "__main__":
    main()

# FIAP · FarmTech Solutions — Fase 4
## Do histórico à decisão: modelo preditivo de irrigação, painel da fazenda e segurança dos dados

> Continuação do repositório da Fase 3 (fork renomeado para **Fase 4**).

### 👥 Integrantes

| Nome completo | RM |
|---|---|
| _Nome do integrante 1_ | RM00000 |
| _Nome do integrante 2_ | RM00000 |
| _Nome do integrante 3_ | RM00000 |
| _Nome do integrante 4_ | RM00000 |
| _Nome do integrante 5_ | RM00000 |

**Tutor(a):** _nome_ · **Coordenador(a):** _nome_

### 🎥 Vídeo demonstrativo
**Link (YouTube, não listado):** _cole aqui o link_

---

## 📌 O que mudou nesta fase

| Fase 3 | Fase 4 |
|---|---|
| Regra fixa no ESP32: liga a bomba se umidade < 40% e pH/P/K ok | **Modelo Scikit-learn** (Gradient Boosting) que antecipa a secagem do solo em 3 h. Acerto de **89,8%** contra **73,6%** da regra no período de teste; detecta **86%** das necessidades de irrigação, contra 35% da regra |
| Histórico em tabelas simples | **Modelo de dados definitivo** com 14 entidades (culturas, talhões, plantios N:N, sensores, leituras, bombas, acionamentos, ocorrências, previsões, versões do modelo, usuários e log). MER, DER, DDL Oracle e dicionário de dados |
| Consultas manuais no banco | **Painel Streamlit** com sensores, status da irrigação, recomendação do modelo, taxa de acerto e ocorrências de campo, com filtros e formulário |
| — | **Ocorrências de campo** (pragas, geada, doenças…) registradas pelo operador com data/hora, talhão, tipo, gravidade, origem (ronda/câmera) e observação |
| Senha no código | **Segurança:** credenciais no `.env` (fora do Git), login com PBKDF2 + bloqueio, perfis de acesso, log de eventos encadeado por hash e **selo HMAC** em cada registro, com detecção de adulteração |

## 🗂️ Estrutura do repositório

```
├── farmtech/                    # pacote Python compartilhado
│   ├── config.py                # lê .env (credenciais nunca no código)
│   ├── db.py                    # modelo físico (SQLAlchemy) – Oracle ou SQLite
│   ├── features.py              # limpeza + atributos (treino e painel usam o mesmo código)
│   ├── regras.py                # regra fixa da Fase 2 e classes de umidade
│   ├── modelo.py                # carga segura do modelo (confere SHA-256) e previsões
│   ├── repositorio.py           # consultas e gravações
│   ├── auth.py                  # login PBKDF2, bloqueio, perfis
│   ├── auditoria.py             # log de segurança com cadeia de hash
│   └── integridade.py           # selos HMAC e verificação
├── ml/
│   ├── treinar_modelo.py        # preparação, CV, métricas, comparação c/ Fase 2, salva modelo
│   ├── modelos/*.joblib         # modelos treinados (classificador + regressor)
│   └── relatorios/              # metricas.json + gráficos
├── dashboard/app.py             # painel Streamlit
├── scripts/
│   ├── setup_demo.py            # cria banco, usuários e histórico de demonstração
│   ├── inicializar_banco.py     # esquema + dados de referência
│   ├── gerar_historico.py       # histórico simulado no formato da Fase 3 (opcional)
│   ├── criar_usuario.py         # cria usuário (senha via getpass)
│   ├── gerar_previsoes.py       # previsões retroativas conferidas (taxa de acerto)
│   ├── verificar_integridade.py # verificação de todos os selos, do log e do modelo
│   └── demo_adulteracao.py      # demonstração: adultera e restaura registros
├── database/
│   ├── ddl/farmtech_oracle.sql  # DDL Oracle (PK, FK, UNIQUE, CHECK, COMMENT)
│   ├── data_modeler/            # projeto .dmd do Oracle SQL Developer Data Modeler + imagens
│   ├── gerar_ddl.py             # gera DDL e dicionário a partir de farmtech/db.py
│   └── gerar_diagramas.py       # gera MER/DER em PNG/PDF (Graphviz)
├── docs/
│   ├── modelo_preditivo.md      # relatório do modelo
│   ├── modelo_dados.md          # lista de informações, MER, cardinalidades, DER
│   ├── dicionario_dados.md      # dicionário de dados completo
│   ├── seguranca.md             # análise de riscos e contramedidas, com evidências
│   └── img/                     # diagramas e prints
├── .env.example                 # modelo documentado das variáveis de ambiente
├── .gitignore                   # ignora .env, banco local, chaves
└── requirements.txt
```

## ▶️ Como executar

**Pré-requisitos:** Python 3.10+ e, para usar o Oracle, acesso ao banco da FIAP (`oracle.fiap.com.br:1521/ORCL`). O driver `oracledb` roda em modo *thin*, sem Instant Client. Sem Oracle, dá para rodar tudo em **SQLite** (`DB_BACKEND=sqlite`).

```bash
# 1. ambiente
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. variáveis de ambiente (NUNCA faça commit do .env)
cp .env.example .env                 # Windows: copy .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # cole em FARMTECH_INTEGRITY_KEY
#   preencha ORACLE_USER / ORACLE_PASSWORD / ORACLE_DSN (ou DB_BACKEND=sqlite)
#   para a demonstração, defina também FARMTECH_ADMIN_PASSWORD, ..._OPERADOR_..., ..._LEITOR_...

# 3. banco: esquema + usuários + histórico
python -m scripts.setup_demo
#    (com histórico real da Fase 3: rode `python -m scripts.inicializar_banco`, crie usuários
#     com `python -m scripts.criar_usuario` e carregue suas leituras em LEITURA/ACIONAMENTO_IRRIGACAO)

# 4. modelo preditivo
python ml/treinar_modelo.py          # CV, métricas, comparação com a Fase 2, salva .joblib
python -m scripts.gerar_previsoes    # previsões conferidas → taxa de acerto no painel

# 5. painel
streamlit run dashboard/app.py       # http://localhost:8501

# 6. segurança
python -m scripts.verificar_integridade
python -m scripts.demo_adulteracao adulterar   # simula invasor → verificação acusa
python -m scripts.demo_adulteracao restaurar
```

Usuários de demonstração: `admin` (ADMIN), `operador` (OPERADOR) e `leitor` (LEITOR), com as senhas que você definiu no `.env`.

> **Regra da Fase 2:** ajuste `REGRA_FASE2` em `farmtech/regras.py` para refletir exatamente a lógica que o grupo embarcou no ESP32. Ela é a linha de base da comparação.
> **Histórico:** `scripts/gerar_historico.py` simula 5 meses (jul–nov/2026, 3 talhões, ciclo horário, 44.064 leituras com 1,5% de falhas e 0,5% de valores fora de faixa) no mesmo formato do banco. Se o grupo já tem o histórico da Fase 3, use-o: treino e painel leem as tabelas.

---

## Parte 1 — Modelo preditivo e painel

### 1.1 Preparação dos dados
Consulta `LEITURA ⋈ SENSOR ⋈ TIPO_SENSOR`, pivotada para uma linha por talhão e ciclo, com o estado da bomba vindo de `ACIONAMENTO_IRRIGACAO`. Leituras fora da faixa física (216) e ausentes (680) são tratadas: umidade e pH por interpolação curta, P e K pelo último valor válido, o restante pela mediana. A **análise de correlação** escolheu os atributos: umidade, tendência (Δ1h, Δ3h), hora do dia (seno/cosseno) e bomba no ciclo anterior. **pH, P e K têm |r| < 0,05 com a necessidade de água** e ficaram de fora, o que uma ablação confirmou sem perda de desempenho.

![Correlação](ml/relatorios/correlacao.png)

### 1.2 Modelo e justificativa
**Classificação binária: "precisa irrigar?"** = o solo está seco (< 40%) agora ou ficará seco nas próximas 3 h. Esse rótulo mede a necessidade real de água e pode ser observado em todo o histórico. Usar o estado da bomba como alvo faria o modelo apenas copiar a regra antiga. Comparamos Regressão Logística, Árvore de Decisão, Random Forest e **Gradient Boosting (escolhido)**, que teve o maior F1 da classe "irrigar" e a menor variância. O ganho vem de capturar a interação não linear entre umidade, tendência e hora do dia. Complemento: um **regressor Ridge** estima a umidade em 3 h (RMSE).

### 1.3 Avaliação

| Validação cruzada temporal (5 dobras) | Acurácia | F1 |
|---|---:|---:|
| Baseline (classe majoritária) | 0,652 | 0,080 |
| Regressão Logística | 0,921 | 0,825 |
| Árvore de Decisão | 0,922 | 0,822 |
| Random Forest | 0,927 | 0,839 |
| **Gradient Boosting** | **0,928** | **0,842** |

| Teste (31/10–30/11, 2.202 ciclos) | Acurácia | Recall | Precisão |
|---|---:|---:|---:|
| **Modelo** | **0,898** | **0,856** | 0,889 |
| Regra fixa da Fase 2 | 0,736 | 0,350 | 1,000 |

![Comparação com a regra da Fase 2](ml/relatorios/comparacao_regra_fase2.png)

| Matriz de confusão — modelo | Matriz de confusão — regra Fase 2 |
|---|---|
| ![](ml/relatorios/matriz_confusao_modelo.png) | ![](ml/relatorios/matriz_confusao_regra.png) |

A regra nunca irriga à toa, mas deixa passar 582 de 895 necessidades: 483 por não antecipar a secagem e 99 por bloqueio de pH/P/K com o solo já seco. Regressão: RMSE de **5,57 p.p.** contra 6,31 da persistência. **Limitações do histórico** (viés da regra antiga, ausência de dados de chuva e temperatura, uma única estação, limiar único para todas as culturas) estão discutidas em **[docs/modelo_preditivo.md](docs/modelo_preditivo.md)**.

### 1.4 Ocorrências de campo
O operador registra no painel o que viu na ronda ou na câmera: talhão, tipo (praga, doença, geada, estresse hídrico, deficiência nutricional…), data/hora, gravidade (Baixa → Crítica), origem e observação. Cada registro é selado com HMAC e gera um evento no log. Correções ficam auditadas com o valor antes e depois.

### 1.5 Painel Streamlit

| Visão geral: recomendação do modelo por talhão | Sensores: umidade e nutrientes ao longo do tempo |
|---|---|
| ![](docs/img/painel_01_visao_geral.png) | ![](docs/img/painel_02_sensores.png) |
| **Irrigação: status da bomba e acionamentos** | **Previsões: métricas e taxa de acerto** |
| ![](docs/img/painel_03_irrigacao.png) | ![](docs/img/painel_04_previsoes.png) |
| **Ocorrências: gráficos, praga por talhão/mês, tabela** | **Formulário de nova ocorrência** |
| ![](docs/img/painel_05_ocorrencias.png) | ![](docs/img/painel_06_nova_ocorrencia.png) |

Filtros na barra lateral: **período, talhões e tipos de ocorrência**.

---

## Parte 2 — Memória e segurança dos dados

### 2.1 Modelo de dados
A lista de informações da Fase 3 foi revisada e ampliada (por exemplo: *ocorrências de praga por talhão no mês*, *taxa de acerto das recomendações*). Dela saíram 14 entidades, cada uma com sua regra de negócio, todas detalhadas em **[docs/modelo_dados.md](docs/modelo_dados.md)**.

| Relacionamento | Cardinalidade |
|---|:-:|
| TALHAO ↔ CULTURA (via **PLANTIO**, associativa) | N:N |
| SENSOR → LEITURA (*um sensor gera muitas leituras*) | 1:N |
| TALHAO → OCORRENCIA (*um talhão registra muitas ocorrências*) | 1:N |
| TALHAO → PREVISAO (*uma previsão se refere a um talhão em um instante*; UNIQUE talhão+modelo+instante) | 1:N |
| TALHAO → SENSOR, TALHAO → BOMBA, BOMBA → ACIONAMENTO, TIPO_SENSOR → SENSOR, TIPO_OCORRENCIA → OCORRENCIA, USUARIO → OCORRENCIA, MODELO_ML → PREVISAO | 1:N |
| PREVISAO → ACIONAMENTO, USUARIO → LOG_SEGURANCA | 0..1:N |

| MER conceitual | DER / modelo lógico |
|---|---|
| ![MER](docs/img/mer_conceitual.png) | ![DER](docs/img/der_modelo_logico.png) |

- **Oracle SQL Developer Data Modeler:** projeto em `database/data_modeler/`, criado pela importação de [`database/ddl/farmtech_oracle.sql`](database/ddl/farmtech_oracle.sql). Passo a passo em [COMO_GERAR.md](database/data_modeler/COMO_GERAR.md).
- **Dicionário de dados:** [docs/dicionario_dados.md](docs/dicionario_dados.md), com tipo Oracle, restrições e descrição de cada coluna. Resumo das tabelas centrais:

| Tabela | Colunas-chave (tipo) |
|---|---|
| LEITURA | ID_LEITURA NUMBER(10) PK · ID_SENSOR NUMBER(10) FK · DATA_HORA DATE · VALOR NUMBER(8,2) · STATUS_QUALIDADE VARCHAR2(12) CHECK · HASH_INTEGRIDADE VARCHAR2(64) · UNIQUE(ID_SENSOR, DATA_HORA) |
| OCORRENCIA | ID_OCORRENCIA PK · ID_TALHAO FK · ID_TIPO_OCORRENCIA FK · ID_USUARIO FK · DATA_HORA_OBSERVACAO DATE · GRAVIDADE NUMBER(10) CHECK 1–4 · ORIGEM VARCHAR2(10) CHECK · OBSERVACAO VARCHAR2(500) · HASH_INTEGRIDADE |
| PREVISAO | ID_PREVISAO PK · ID_TALHAO FK · ID_MODELO FK · DATA_HORA_REFERENCIA DATE · HORIZONTE_H · PROB_SECA NUMBER(5,4) · UMIDADE_PREVISTA NUMBER(5,2) · RECOMENDACAO CHECK · DECISAO_REGRA_FASE2 · CLASSE_REAL · ACERTOU · HASH_INTEGRIDADE |
| ACIONAMENTO_IRRIGACAO | ID_ACIONAMENTO PK · ID_BOMBA FK · DATA_HORA_INICIO/FIM DATE (CHECK fim > início) · ORIGEM CHECK · ID_PREVISAO FK (nula) |
| PLANTIO | ID_PLANTIO PK · ID_TALHAO FK · ID_CULTURA FK · DATA_PLANTIO · DATA_COLHEITA_PREVISTA · DATA_COLHEITA |

### 2.2 Segurança cibernética
Análise completa (ativos, ameaças, vetores, matriz impacto × probabilidade) e evidências em **[docs/seguranca.md](docs/seguranca.md)**.

| Contramedida implementada | Onde |
|---|---|
| **Credenciais fora do código:** `.env` ignorado pelo Git + `.env.example` documentado; a aplicação não sobe sem as variáveis | `farmtech/config.py`, `.gitignore`, `.env.example` |
| **Autenticação no painel:** PBKDF2-SHA256 com salt, política de senha, bloqueio após 5 falhas, mensagem genérica, expiração de sessão | `farmtech/auth.py`, `dashboard/app.py` |
| **Controle de acesso por perfil** (LEITOR / OPERADOR / ADMIN) | `farmtech/auth.py` |
| **Registro de eventos de segurança** (logins, bloqueios, criação/alteração de ocorrências) em log **encadeado por hash** | `farmtech/auditoria.py` |
| **Integridade por hash (HMAC-SHA256)** em leituras, acionamentos, ocorrências e previsões, com verificação no painel e na CLI | `farmtech/integridade.py`, `scripts/verificar_integridade.py` |
| **Integridade do modelo:** SHA-256 do `.joblib` conferido antes de carregar | `farmtech/modelo.py` |
| Consultas parametrizadas e validação de formulários | `farmtech/repositorio.py` |

| Conta bloqueada após tentativas | Adulteração detectada |
|---|---|
| ![](docs/img/sec_02_conta_bloqueada.png) | ![](docs/img/sec_04_adulteracao_detectada.png) |

---

## 🚀 Próximos passos (Ir Além)
- Enviar a recomendação do modelo e os alertas de ocorrência grave ao **display LCD do ESP32** (I2C), via endpoint leve que devolve `IRRIGAR`/`NAO_IRRIGAR`.
- **Clusterização (K-Means)** das leituras de pH, P e K para descobrir perfis de solo por talhão.
- Integrar previsão do tempo (chuva) ao modelo, o principal limite atual do RMSE.

## 📋 Licença
Projeto acadêmico — FIAP, curso de Inteligência Artificial. MODELO GIT FIAP por Fiap está licenciado sob Attribution 4.0 International.

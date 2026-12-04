# Dicionário de dados — FarmTech Solutions (Fase 4)

> Gerado automaticamente por `database/gerar_ddl.py` a partir de `farmtech/db.py`. Tipos no dialeto Oracle.

## CULTURA

_Culturas agrícolas manejadas pela fazenda_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_CULTURA | NUMBER(10) | PK | Identificador da cultura |
| NOME | VARCHAR2(60 CHAR) | UNIQUE, NOT NULL | Nome comum da cultura (ex.: Soja) |
| NOME_CIENTIFICO | VARCHAR2(100 CHAR) |  | Nome científico |
| UMIDADE_MIN_IDEAL | NUMBER(5, 2) |  | Umidade do solo mínima ideal (%) |
| UMIDADE_MAX_IDEAL | NUMBER(5, 2) |  | Umidade do solo máxima ideal (%) |
| PH_MIN_IDEAL | NUMBER(4, 2) |  | pH mínimo ideal |
| PH_MAX_IDEAL | NUMBER(4, 2) |  | pH máximo ideal |

- **UQ_CULTURA_NOME** (UNIQUE): NOME

## MODELO_ML

_Versões treinadas dos modelos preditivos_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_MODELO | NUMBER(10) | PK | Identificador da versão do modelo |
| NOME | VARCHAR2(60 CHAR) | NOT NULL | Nome do modelo |
| VERSAO | VARCHAR2(20 CHAR) | NOT NULL | Versão (data/hora do treino) |
| ALGORITMO | VARCHAR2(60 CHAR) | NOT NULL | Algoritmo Scikit-learn |
| TAREFA | VARCHAR2(15 CHAR) | NOT NULL | CLASSIFICACAO ou REGRESSAO |
| DATA_TREINO | DATE | NOT NULL | Data/hora do treino |
| METRICA_CV | NUMBER(8, 4) |  | Métrica média na validação cruzada (acurácia ou RMSE) |
| METRICA_TESTE | NUMBER(8, 4) |  | Métrica no conjunto de teste |
| ARQUIVO | VARCHAR2(200 CHAR) | NOT NULL | Caminho do artefato .joblib |
| HASH_ARQUIVO | VARCHAR2(64 CHAR) | NOT NULL | SHA-256 do artefato (detecta troca do modelo) |

- **UQ_MODELO_VERSAO** (UNIQUE): NOME, VERSAO

## TALHAO

_Divisão física da fazenda onde ocorre o manejo_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_TALHAO | NUMBER(10) | PK | Identificador do talhão |
| CODIGO | VARCHAR2(10 CHAR) | UNIQUE, NOT NULL | Código curto do talhão (ex.: T1) |
| NOME | VARCHAR2(60 CHAR) | NOT NULL | Nome descritivo do talhão |
| AREA_HA | NUMBER(8, 2) | NOT NULL | Área do talhão em hectares |
| TIPO_SOLO | VARCHAR2(30 CHAR) |  | Textura do solo (arenoso, argiloso, misto) |
| LATITUDE | NUMBER(9, 6) |  | Latitude do centróide |
| LONGITUDE | NUMBER(9, 6) |  | Longitude do centróide |

- **UQ_TALHAO_CODIGO** (UNIQUE): CODIGO
- **CK_TALHAO_AREA** (CHECK): `area_ha > 0`

## TIPO_OCORRENCIA

_Domínio dos tipos de ocorrência de campo_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_TIPO_OCORRENCIA | NUMBER(10) | PK | Identificador do tipo de ocorrência |
| NOME | VARCHAR2(60 CHAR) | UNIQUE, NOT NULL | Nome do tipo (ex.: Praga - lagarta) |
| CATEGORIA | VARCHAR2(20 CHAR) | NOT NULL | PRAGA, DOENCA, CLIMA, NUTRICAO, OUTRO |
| DESCRICAO | VARCHAR2(200 CHAR) |  | Como reconhecer no campo |

- **UQ_TIPO_OCORRENCIA_NOME** (UNIQUE): NOME

## TIPO_SENSOR

_Domínio dos tipos de sensores e suas faixas válidas_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_TIPO_SENSOR | NUMBER(10) | PK | Identificador do tipo de sensor |
| GRANDEZA | VARCHAR2(20 CHAR) | UNIQUE, NOT NULL | Grandeza medida: UMIDADE, PH, FOSFORO, POTASSIO |
| DESCRICAO | VARCHAR2(100 CHAR) |  | Descrição do sensor/medição |
| UNIDADE | VARCHAR2(10 CHAR) | NOT NULL | Unidade de medida (%, pH, mg/dm3) |
| VALOR_MIN_VALIDO | NUMBER(8, 2) | NOT NULL | Menor valor fisicamente válido (abaixo = fora de faixa) |
| VALOR_MAX_VALIDO | NUMBER(8, 2) | NOT NULL | Maior valor fisicamente válido (acima = fora de faixa) |

- **UQ_TIPO_SENSOR_GRANDEZA** (UNIQUE): GRANDEZA

## USUARIO

_Usuários do painel e seus perfis de acesso_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_USUARIO | NUMBER(10) | PK | Identificador do usuário |
| LOGIN | VARCHAR2(40 CHAR) | UNIQUE, NOT NULL | Login de acesso ao painel |
| NOME | VARCHAR2(100 CHAR) | NOT NULL | Nome completo |
| PERFIL | VARCHAR2(12 CHAR) | NOT NULL | ADMIN, OPERADOR ou LEITOR |
| SENHA_HASH | VARCHAR2(128 CHAR) | NOT NULL | PBKDF2-HMAC-SHA256 da senha (nunca a senha) |
| SENHA_SALT | VARCHAR2(64 CHAR) | NOT NULL | Salt aleatório da senha (hex) |
| ATIVO | VARCHAR2(1 CHAR) | NOT NULL, DEFAULT 'S' | S = ativo, N = desativado |
| TENTATIVAS_FALHAS | NUMBER(10) | NOT NULL, DEFAULT '0' | Tentativas de login malsucedidas consecutivas |
| BLOQUEADO_ATE | DATE |  | Bloqueio temporário por excesso de tentativas |
| DATA_CRIACAO | DATE | NOT NULL | Data de criação do usuário |

- **CK_USUARIO_PERFIL** (CHECK): `perfil IN ('ADMIN','OPERADOR','LEITOR')`
- **UQ_USUARIO_LOGIN** (UNIQUE): LOGIN
- **CK_USUARIO_ATIVO** (CHECK): `ativo IN ('S','N')`

## BOMBA

_Atuadores de irrigação (relé + bomba)_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_BOMBA | NUMBER(10) | PK | Identificador da bomba |
| CODIGO | VARCHAR2(20 CHAR) | UNIQUE, NOT NULL | Código da bomba/relé |
| ID_TALHAO | NUMBER(10) | FK → TALHAO, NOT NULL | Talhão atendido pela bomba |
| VAZAO_LH | NUMBER(8, 2) |  | Vazão nominal (litros/hora) |

- **UQ_BOMBA_CODIGO** (UNIQUE): CODIGO

## LOG_SEGURANCA

_Trilha de auditoria encadeada por hash (append-only)_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_LOG | NUMBER(10) | PK | Identificador sequencial do evento |
| DATA_HORA | DATE | NOT NULL | Instante do evento |
| ID_USUARIO | NUMBER(10) | FK → USUARIO | Usuário autenticado (nulo se login inválido) |
| LOGIN_INFORMADO | VARCHAR2(40 CHAR) |  | Login digitado (mesmo se inexistente) |
| EVENTO | VARCHAR2(30 CHAR) | NOT NULL | LOGIN_OK, LOGIN_FALHA, CONTA_BLOQUEADA, LOGOUT, OCORRENCIA_CRIADA, ... |
| DETALHE | VARCHAR2(500 CHAR) |  | Detalhes do evento |
| HASH_ANTERIOR | VARCHAR2(64 CHAR) | NOT NULL | hash_registro do evento anterior (cadeia) |
| HASH_REGISTRO | VARCHAR2(64 CHAR) | NOT NULL | HMAC do evento + hash_anterior |

## OCORRENCIA

_Ocorrências de campo observadas nas rondas ou câmeras_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_OCORRENCIA | NUMBER(10) | PK | Identificador da ocorrência |
| ID_TALHAO | NUMBER(10) | FK → TALHAO, NOT NULL | Talhão onde a ocorrência foi observada |
| ID_TIPO_OCORRENCIA | NUMBER(10) | FK → TIPO_OCORRENCIA, NOT NULL | Tipo da ocorrência |
| ID_USUARIO | NUMBER(10) | FK → USUARIO, NOT NULL | Operador que registrou |
| DATA_HORA_OBSERVACAO | DATE | NOT NULL | Quando foi observada no campo |
| GRAVIDADE | NUMBER(10) | NOT NULL | 1 Baixa, 2 Média, 3 Alta, 4 Crítica |
| ORIGEM | VARCHAR2(10 CHAR) | NOT NULL | RONDA ou CAMERA |
| OBSERVACAO | VARCHAR2(500 CHAR) |  | Descrição livre do operador |
| DATA_HORA_REGISTRO | DATE | NOT NULL | Quando foi registrada no sistema |
| DATA_HORA_ALTERACAO | DATE |  | Última alteração pelo painel |
| HASH_INTEGRIDADE | VARCHAR2(64 CHAR) |  | HMAC-SHA256 do conteúdo do registro (verificação de integridade) |

- **CK_OCORR_ORIGEM** (CHECK): `origem IN ('RONDA','CAMERA')`
- **CK_OCORR_GRAVIDADE** (CHECK): `gravidade BETWEEN 1 AND 4`

## PLANTIO

_Associativa N:N entre TALHAO e CULTURA ao longo das safras_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_PLANTIO | NUMBER(10) | PK | Identificador do plantio |
| ID_TALHAO | NUMBER(10) | FK → TALHAO, NOT NULL | Talhão plantado |
| ID_CULTURA | NUMBER(10) | FK → CULTURA, NOT NULL | Cultura plantada |
| DATA_PLANTIO | DATE | NOT NULL | Data do plantio |
| DATA_COLHEITA_PREVISTA | DATE |  | Data prevista de colheita |
| DATA_COLHEITA | DATE |  | Data efetiva de colheita (nula enquanto em campo) |

- **UQ_PLANTIO** (UNIQUE): ID_TALHAO, ID_CULTURA, DATA_PLANTIO

## PREVISAO

_Previsões e recomendações do modelo por talhão e instante_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_PREVISAO | NUMBER(10) | PK | Identificador da previsão |
| ID_TALHAO | NUMBER(10) | FK → TALHAO, NOT NULL | Talhão ao qual a previsão se refere |
| ID_MODELO | NUMBER(10) | FK → MODELO_ML, NOT NULL | Versão do modelo que gerou a previsão |
| DATA_HORA_REFERENCIA | DATE | NOT NULL | Instante das leituras usadas |
| HORIZONTE_H | NUMBER(10) | NOT NULL | Horizonte da previsão em horas |
| CLASSE_PREVISTA | VARCHAR2(10 CHAR) | NOT NULL | SECA, MODERADA ou UMIDA no horizonte |
| PROB_SECA | NUMBER(5, 4) | NOT NULL | Probabilidade estimada de solo seco no horizonte |
| UMIDADE_PREVISTA | NUMBER(5, 2) |  | Umidade estimada no horizonte (%) — regressor |
| RECOMENDACAO | VARCHAR2(12 CHAR) | NOT NULL | IRRIGAR ou NAO_IRRIGAR |
| DECISAO_REGRA_FASE2 | VARCHAR2(12 CHAR) |  | Decisão que a regra fixa da Fase 2 tomaria |
| CLASSE_REAL | VARCHAR2(10 CHAR) |  | Classe observada no horizonte (preenchida depois) |
| ACERTOU | VARCHAR2(1 CHAR) |  | S/N: recomendação conferida com o observado |
| DATA_HORA_GERACAO | DATE | NOT NULL | Quando a previsão foi gerada |
| HASH_INTEGRIDADE | VARCHAR2(64 CHAR) |  | HMAC-SHA256 do conteúdo do registro (verificação de integridade) |

- **UQ_PREVISAO** (UNIQUE): ID_TALHAO, ID_MODELO, DATA_HORA_REFERENCIA
- **CK_PREVISAO_RECOM** (CHECK): `recomendacao IN ('IRRIGAR','NAO_IRRIGAR')`

## SENSOR

_Sensores físicos instalados nos talhões_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_SENSOR | NUMBER(10) | PK | Identificador do sensor |
| CODIGO | VARCHAR2(20 CHAR) | UNIQUE, NOT NULL | Código do sensor no ESP32 (ex.: T1-UMID) |
| ID_TALHAO | NUMBER(10) | FK → TALHAO, NOT NULL | Talhão onde o sensor está instalado |
| ID_TIPO_SENSOR | NUMBER(10) | FK → TIPO_SENSOR, NOT NULL | Tipo/grandeza do sensor |
| MODELO | VARCHAR2(40 CHAR) |  | Modelo físico (DHT22, LDR, botão...) |
| DATA_INSTALACAO | DATE | NOT NULL | Data de instalação |
| ATIVO | VARCHAR2(1 CHAR) | NOT NULL, DEFAULT 'S' | S = ativo, N = desativado |

- **CK_SENSOR_ATIVO** (CHECK): `ativo IN ('S','N')`
- **UQ_SENSOR_CODIGO** (UNIQUE): CODIGO

## ACIONAMENTO_IRRIGACAO

_Ciclos em que a bomba de irrigação ficou ligada_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_ACIONAMENTO | NUMBER(10) | PK | Identificador do acionamento |
| ID_BOMBA | NUMBER(10) | FK → BOMBA, NOT NULL | Bomba acionada |
| DATA_HORA_INICIO | DATE | NOT NULL | Início do ciclo com bomba ligada |
| DATA_HORA_FIM | DATE | NOT NULL | Fim do ciclo |
| ORIGEM | VARCHAR2(12 CHAR) | NOT NULL | REGRA_FASE2, MODELO ou MANUAL |
| ID_PREVISAO | NUMBER(10) | FK → PREVISAO | Previsão que motivou o acionamento (origem MODELO) |
| HASH_INTEGRIDADE | VARCHAR2(64 CHAR) |  | HMAC-SHA256 do conteúdo do registro (verificação de integridade) |

- **CK_ACION_PERIODO** (CHECK): `data_hora_fim > data_hora_inicio`
- **CK_ACION_ORIGEM** (CHECK): `origem IN ('REGRA_FASE2','MODELO','MANUAL')`

## LEITURA

_Leituras dos sensores (histórico da Fase 3)_

| Coluna | Tipo Oracle | Restrições | Descrição |
|---|---|---|---|
| ID_LEITURA | NUMBER(10) | PK | Identificador da leitura |
| ID_SENSOR | NUMBER(10) | FK → SENSOR, NOT NULL | Sensor que gerou a leitura |
| DATA_HORA | DATE | NOT NULL | Instante da leitura (ciclo horário) |
| VALOR | NUMBER(8, 2) |  | Valor medido (nulo = falha de leitura) |
| STATUS_QUALIDADE | VARCHAR2(12 CHAR) | NOT NULL, DEFAULT 'OK' | OK, AUSENTE ou FORA_FAIXA (classificado na carga) |
| HASH_INTEGRIDADE | VARCHAR2(64 CHAR) |  | HMAC-SHA256 do conteúdo do registro (verificação de integridade) |

- **CK_LEITURA_STATUS** (CHECK): `status_qualidade IN ('OK','AUSENTE','FORA_FAIXA')`
- **UQ_LEITURA_SENSOR_INSTANTE** (UNIQUE): ID_SENSOR, DATA_HORA

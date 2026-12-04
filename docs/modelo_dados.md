# Modelo de dados da fazenda — MER, DER e modelo lógico

Artefatos:
- MER conceitual: [`docs/img/mer_conceitual.png`](img/mer_conceitual.png) / `.pdf`
- DER / modelo lógico: [`docs/img/der_modelo_logico.png`](img/der_modelo_logico.png) / `.pdf`
- DDL Oracle: [`database/ddl/farmtech_oracle.sql`](../database/ddl/farmtech_oracle.sql)
- Projeto do Oracle SQL Developer Data Modeler: `database/data_modeler/` (ver [COMO_GERAR.md](../database/data_modeler/COMO_GERAR.md))
- Dicionário de dados completo: [`docs/dicionario_dados.md`](dicionario_dados.md)

## 1. Revisão da lista de informações (Fase 3 → Fase 4)

Na Fase 3 a lista cobria as leituras dos sensores e o estado da bomba. O painel e o modelo da Fase 4 exigem mais informações:

| # | Informação / pergunta do negócio | Origem na Fase 3? | Onde fica agora |
|---|---|:-:|---|
| 1 | Umidade, pH, P e K de cada talhão a cada ciclo | ✅ | LEITURA + SENSOR + TIPO_SENSOR |
| 2 | Qual sensor gerou a leitura e se ela é confiável (ausente/fora de faixa) | parcial | LEITURA.STATUS_QUALIDADE, TIPO_SENSOR.VALOR_MIN/MAX_VALIDO |
| 3 | Quando a bomba ligou, por quanto tempo e por quê (regra, modelo, manual) | parcial | ACIONAMENTO_IRRIGACAO.ORIGEM / ID_PREVISAO |
| 4 | Qual cultura está em cada talhão e desde quando | ❌ | PLANTIO (TALHAO N:N CULTURA) |
| 5 | Faixas ideais de umidade e pH por cultura | ❌ | CULTURA |
| 6 | **Quantas ocorrências de praga houve por talhão no mês** | ❌ | OCORRENCIA + TIPO_OCORRENCIA (categoria PRAGA) |
| 7 | Gravidade, origem (ronda/câmera) e autor de cada ocorrência | ❌ | OCORRENCIA, USUARIO |
| 8 | O que o modelo recomendou, para qual talhão e instante | ❌ | PREVISAO |
| 9 | **Taxa de acerto das recomendações de irrigação** | ❌ | PREVISAO.ACERTOU (conferida após o horizonte) |
| 10 | O que a regra da Fase 2 teria decidido no mesmo instante | ❌ | PREVISAO.DECISAO_REGRA_FASE2 |
| 11 | Qual versão do modelo gerou cada previsão e se o arquivo é o original | ❌ | MODELO_ML (HASH_ARQUIVO) |
| 12 | Quem acessa o painel e com qual perfil | ❌ | USUARIO |
| 13 | Tentativas de login, bloqueios e alterações de ocorrências | ❌ | LOG_SEGURANCA (cadeia de hash) |
| 14 | O registro foi alterado fora do sistema? | ❌ | HASH_INTEGRIDADE (HMAC) em LEITURA, ACIONAMENTO, OCORRENCIA, PREVISAO |

Exemplos de consultas que respondem às perguntas novas:

```sql
-- (6) Ocorrências de praga por talhão no mês
SELECT t.codigo, TO_CHAR(o.data_hora_observacao,'YYYY-MM') AS mes, COUNT(*) AS qtd
  FROM ocorrencia o JOIN talhao t ON t.id_talhao = o.id_talhao
  JOIN tipo_ocorrencia tp ON tp.id_tipo_ocorrencia = o.id_tipo_ocorrencia
 WHERE tp.categoria = 'PRAGA'
 GROUP BY t.codigo, TO_CHAR(o.data_hora_observacao,'YYYY-MM')
 ORDER BY 2, 1;

-- (9) Taxa de acerto das recomendações por talhão e modelo
SELECT t.codigo, m.versao,
       ROUND(AVG(CASE p.acertou WHEN 'S' THEN 1 ELSE 0 END)*100, 1) AS taxa_acerto_pct,
       COUNT(*) AS previsoes_conferidas
  FROM previsao p JOIN talhao t ON t.id_talhao = p.id_talhao
  JOIN modelo_ml m ON m.id_modelo = p.id_modelo
 WHERE p.acertou IS NOT NULL
 GROUP BY t.codigo, m.versao;
```

## 2. Entidades, atributos e regras de negócio

| Entidade | Principais atributos | Regra de negócio que a justifica |
|---|---|---|
| **CULTURA** | nome, nome científico, faixas ideais de umidade e pH | Cada cultura tem exigências próprias de água e acidez. A recomendação e os alertas precisam saber o que está plantado. |
| **TALHAO** | código, nome, área (ha), tipo de solo, coordenadas | O manejo é feito por talhão: sensores, bomba, ocorrências e previsões sempre se referem a um talhão. |
| **PLANTIO** *(associativa)* | data de plantio, colheita prevista/efetiva | Um talhão recebe culturas diferentes ao longo das safras, e uma cultura ocupa vários talhões (**N:N**). O plantio guarda *quando* cada combinação vale. |
| **TIPO_SENSOR** | grandeza, unidade, faixa válida (mín./máx.) | Define o que é leitura fisicamente possível. Valores fora da faixa são marcados e não entram no modelo. |
| **SENSOR** | código no ESP32, modelo, data de instalação, ativo | Cada dispositivo físico pertence a um talhão e mede uma grandeza. A troca de sensor não apaga o histórico. |
| **LEITURA** | data/hora, valor, status de qualidade, hash | O histórico de medições é a matéria-prima do modelo. Um sensor gera **muitas** leituras, no máximo uma por instante (UNIQUE sensor+data_hora). |
| **BOMBA** | código, vazão | Atuador de irrigação de um talhão. Separada do talhão para permitir mais de uma bomba ou trocas. |
| **ACIONAMENTO_IRRIGACAO** | início, fim, origem (REGRA_FASE2/MODELO/MANUAL), previsão que motivou, hash | Registra cada ciclo em que a bomba ficou ligada e **por que**, para auditar se a irrigação seguiu a regra, o modelo ou o operador. |
| **TIPO_OCORRENCIA** | nome, categoria (PRAGA, DOENCA, CLIMA, NUTRICAO, OUTRO), descrição | Padroniza o que o operador pode registrar e permite contar ocorrências por categoria. |
| **OCORRENCIA** | data/hora observada, gravidade 1–4, origem (RONDA/CAMERA), observação, data de registro/alteração, hash | O que o produtor vê no campo (praga nas folhas, queimadura por geada…) entra como evento datado no talhão. Não há processamento de imagem nesta fase. |
| **MODELO_ML** | nome, versão, algoritmo, tarefa, métricas, arquivo, SHA-256 | Cada previsão precisa ser rastreável até a versão do modelo. O hash impede usar um arquivo .joblib trocado. |
| **PREVISAO** | instante de referência, horizonte, prob. de solo seco, umidade prevista, classe, recomendação, decisão da regra da Fase 2, classe real, acertou, hash | "Uma previsão se refere a um talhão em um instante" (UNIQUE talhão+modelo+instante). Guardar o realizado permite medir a taxa de acerto. |
| **USUARIO** | login, nome, perfil (ADMIN/OPERADOR/LEITOR), hash+salt da senha, tentativas, bloqueio | Controle de acesso ao painel: o operador registra ocorrências, o leitor só consulta e o admin vê a segurança. |
| **LOG_SEGURANCA** | data/hora, usuário, login informado, evento, detalhe, hash anterior, hash do registro | Trilha de auditoria append-only de logins, bloqueios e alterações. O encadeamento por hash denuncia remoção ou edição. |

## 3. Relacionamentos e cardinalidades

| Relacionamento | Cardinalidade | Leitura | Implementação |
|---|:-:|---|---|
| TALHAO — CULTURA | **N:N** | um talhão tem várias culturas ao longo do tempo; uma cultura está em vários talhões | tabela associativa **PLANTIO** (FK id_talhao, FK id_cultura) |
| TALHAO — SENSOR | 1:N | um talhão possui vários sensores | FK SENSOR.ID_TALHAO |
| TIPO_SENSOR — SENSOR | 1:N | um tipo classifica vários sensores | FK SENSOR.ID_TIPO_SENSOR |
| **SENSOR — LEITURA** | **1:N** | **um sensor gera muitas leituras** | FK LEITURA.ID_SENSOR |
| TALHAO — BOMBA | 1:N | um talhão é irrigado por uma ou mais bombas | FK BOMBA.ID_TALHAO |
| BOMBA — ACIONAMENTO | 1:N | uma bomba realiza muitos acionamentos | FK ACIONAMENTO.ID_BOMBA |
| PREVISAO — ACIONAMENTO | 0..1:N | um acionamento pode ser motivado por uma previsão (opcional) | FK ACIONAMENTO.ID_PREVISAO (nula) |
| **TALHAO — OCORRENCIA** | **1:N** | **um talhão registra muitas ocorrências** | FK OCORRENCIA.ID_TALHAO |
| TIPO_OCORRENCIA — OCORRENCIA | 1:N | um tipo tipifica muitas ocorrências | FK OCORRENCIA.ID_TIPO_OCORRENCIA |
| USUARIO — OCORRENCIA | 1:N | um operador reporta muitas ocorrências | FK OCORRENCIA.ID_USUARIO |
| **TALHAO — PREVISAO** | **1:N** | **uma previsão se refere a um talhão em um instante** | FK PREVISAO.ID_TALHAO + UNIQUE (talhão, modelo, instante) |
| MODELO_ML — PREVISAO | 1:N | uma versão do modelo emite muitas previsões | FK PREVISAO.ID_MODELO |
| USUARIO — LOG_SEGURANCA | 0..1:N | um evento pode não ter usuário (login inexistente) | FK LOG_SEGURANCA.ID_USUARIO (nula) |

![MER](img/mer_conceitual.png)

## 4. Modelo lógico (DER)

![DER](img/der_modelo_logico.png)

Decisões de modelagem:
- **Chaves substitutas** `NUMBER(10) GENERATED BY DEFAULT AS IDENTITY` em todas as tabelas, mais **UNIQUE** nas chaves naturais (`SENSOR.CODIGO`, `TALHAO.CODIGO`, `(ID_SENSOR, DATA_HORA)` em LEITURA, etc.).
- **LEITURA normalizada** (uma linha por sensor e instante, em vez de colunas umidade/pH/P/K): permite incluir novos tipos de sensor sem mudar o esquema. A visão "uma linha por ciclo" usada pelo modelo é montada por pivotamento na consulta.
- **Domínios em tabelas** (TIPO_SENSOR, TIPO_OCORRENCIA) e **CHECK** para enumerações curtas (perfil, origem, gravidade, status).
- **Tipos de dados:** `DATE` (no Oracle guarda data e hora até segundos) para instantes; `NUMBER(p,s)` dimensionado à grandeza (umidade `NUMBER(5,2)`, probabilidade `NUMBER(5,4)`); `VARCHAR2` com limite para textos; `VARCHAR2(64)` para hashes SHA-256 em hexadecimal; `VARCHAR2(1)` S/N para booleanos (Oracle 19c não tem BOOLEAN em tabelas).
- O dicionário de dados com todas as colunas, tipos, restrições e descrições está em [`dicionario_dados.md`](dicionario_dados.md). As descrições também estão no banco (`COMMENT ON`) e aparecem no Data Modeler.

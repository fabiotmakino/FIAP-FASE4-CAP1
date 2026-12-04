# Segurança cibernética — análise de riscos e contramedidas

FarmTech Solutions · Fase 4 · Parte 2

## 1. Contexto e escopo

O sistema reúne, em um só lugar, o histórico dos sensores, as ocorrências de campo, o modelo de irrigação e as decisões que ele recomenda. Com isso, ele passa a ser alvo de ataque. Um invasor pode **esconder uma praga** (prejuízo na safra), **forçar ou impedir irrigações** (perda de água, energia ou lavoura) ou usar as credenciais do banco para chegar a outros sistemas da FIAP/empresa.

```
ESP32 (sensores, relé) ──► coletor/scripts Python ──► Oracle (LEITURA, ACIONAMENTO…)
                                                           ▲
Operador / Gestor ──► navegador ──► Painel Streamlit ──────┘──► modelo .joblib
```

## 2. Ativos

| ID | Ativo | Por que importa | C / I / D* |
|---|---|---|---|
| A1 | Histórico de sensores (LEITURA, ACIONAMENTO_IRRIGACAO) | Base do treino do modelo e da auditoria da irrigação | Média / **Alta** / Média |
| A2 | Ocorrências de campo (OCORRENCIA) | Decisões de controle de pragas e seguro agrícola | Média / **Alta** / Média |
| A3 | Modelo treinado (.joblib) e previsões (PREVISAO) | Decide ligar/desligar a bomba; um `.joblib` executa código ao ser carregado | Baixa / **Alta** / Média |
| A4 | Credenciais do banco Oracle e chave HMAC (`.env`) | Dão acesso direto aos dados e permitem forjar selos | **Alta** / Alta / Alta |
| A5 | Contas do painel (USUARIO) | Porta de entrada para ver e alterar dados | **Alta** / Alta / Média |
| A6 | Trilha de auditoria (LOG_SEGURANCA) | Evidência de quem fez o quê | Média / **Alta** / Média |
| A7 | Painel Streamlit e servidor | Disponibilidade da visão do gestor | Baixa / Média / **Média** |

\*C/I/D = Confidencialidade / Integridade / Disponibilidade exigidas.

## 3. Ameaças e vetores de ataque

| ID | Ameaça | Vetor | Ativos |
|---|---|---|---|
| T1 | **Vazamento de credenciais no repositório** | senha do Oracle ou chave escrita no código e enviada ao GitHub (mesmo em repositório privado: forks, colaboradores, histórico do git) | A4 |
| T2 | **Acesso indevido ao painel** | painel sem login; senha fraca; força bruta; sessão esquecida aberta | A2, A3, A5 |
| T3 | **Adulteração de registros** | `UPDATE` direto no banco por quem tem a senha (ex-integrante, script malicioso), ou edição pelo painel sem rastro | A1, A2, A3 |
| T4 | Escalonamento de privilégio | leitor ou operador acessando funções de administrador | A5, A6 |
| T5 | Repúdio / apagamento de rastros | apagar ou editar linhas do log para esconder um acesso | A6 |
| T6 | Troca do modelo por um arquivo malicioso | substituir o `.joblib` (execução de código ao desserializar ou modelo "envenenado" que nunca irriga) | A3 |
| T7 | Injeção de SQL | entrada de formulário concatenada em SQL | A1–A6 |
| T8 | Dados falsos vindos do ESP32 | sensor adulterado ou spoofing na rede enviando leituras impossíveis | A1 |
| T9 | Interceptação de tráfego | painel servido em HTTP em rede aberta | A5 |
| T10 | Indisponibilidade | queda do banco/servidor, excesso de requisições | A7 |

## 4. Classificação de riscos (impacto × probabilidade)

Escala 1 (baixo) a 3 (alto); **risco = impacto × probabilidade**. 1–2 baixo, 3–4 médio, 6–9 alto. Valores *antes* das contramedidas.

| Ameaça | Impacto | Probabilidade | Risco | Tratamento | Risco residual |
|---|:-:|:-:|:-:|---|:-:|
| T1 Vazamento de credenciais | 3 | 3 | **9 – Alto** | C1 | 2 – Baixo |
| T2 Acesso indevido ao painel | 3 | 3 | **9 – Alto** | C2, C3 | 3 – Médio |
| T3 Adulteração de registros | 3 | 2 | **6 – Alto** | C4, C5 | 2 – Baixo (detectada) |
| T5 Apagamento de rastros | 2 | 2 | 4 – Médio | C5 | 2 – Baixo |
| T6 Troca do modelo | 3 | 1 | 3 – Médio | C6 | 1 – Baixo |
| T4 Escalonamento de privilégio | 2 | 2 | 4 – Médio | C3 | 2 – Baixo |
| T7 Injeção de SQL | 3 | 1 | 3 – Médio | C7 | 1 – Baixo |
| T8 Dados falsos do ESP32 | 2 | 2 | 4 – Médio | C8 (parcial) | 3 – Médio |
| T9 Interceptação | 2 | 2 | 4 – Médio | recomendação R1 | 4 – Médio |
| T10 Indisponibilidade | 2 | 1 | 2 – Baixo | aceito | 2 – Baixo |

```
            Probabilidade →
             1 baixa     2 média        3 alta
Impacto 3 │ T6, T7    │ T3          │ T1, T2
Impacto 2 │ T10       │ T4,T5,T8,T9 │
Impacto 1 │           │             │
```

## 5. Contramedidas implementadas

### C1 — Credenciais fora do código *(T1)*
- Toda configuração sensível vem de **variáveis de ambiente**, carregadas de um arquivo `.env` local (`farmtech/config.py`, via `python-dotenv`).
- `.env` está no **`.gitignore`** (junto com `*.pem`, `wallet/`, `.streamlit/secrets.toml` e o banco local). O repositório traz apenas o **[`.env.example`](../.env.example)** documentado, com valores fictícios.
- Se uma variável obrigatória faltar, a aplicação **não sobe** e mostra uma mensagem clara. Não existe "senha padrão" no código. A URL de conexão nunca é registrada em log.
- Senhas iniciais de usuários são digitadas com `getpass` (`scripts/criar_usuario.py`) ou lidas de variável de ambiente só no setup de demonstração.

Evidência:
```
$ git check-ignore -v .env data/farmtech.db
.gitignore:2:.env	.env
.gitignore:12:data/*.db	data/farmtech.db
$ git status --porcelain | grep -E "\.env|\.db"
?? .env.example          ← só o exemplo entra no repositório
$ grep -rnE "password *=|senha *= *['\"]" --include=*.py .
(nenhum resultado)
```

### C2 — Autenticação no painel *(T2)*
- Tela de login obrigatória: nenhum dado é consultado antes da autenticação (`st.stop()`).
- Senhas guardadas com **PBKDF2-HMAC-SHA256** (310.000 iterações, configurável) e **salt aleatório de 128 bits por usuário**. O banco nunca guarda a senha.
- **Política de senha:** mínimo de 10 caracteres, com letras e números.
- **Bloqueio contra força bruta:** após 5 falhas consecutivas, a conta fica bloqueada por 15 minutos (configurável no `.env`).
- **Mensagem genérica** ("Usuário ou senha inválidos"), com o hash calculado mesmo para login inexistente, para não revelar quais usuários existem.
- Comparação em tempo constante (`hmac.compare_digest`).
- **Expiração de sessão** após 30 min sem interação.

| Login inválido | Conta bloqueada após tentativas |
|---|---|
| ![](img/sec_01_login_falha.png) | ![](img/sec_02_conta_bloqueada.png) |

Senhas no banco (apenas hash e salt):
```
   login   perfil        senha_hash_inicio                       senha_salt
   admin    ADMIN 1771f12b0c853d524976383e… abe9eb2a3d6d54400cf2e44f6b934549
operador OPERADOR 00ac6fba8c4092e8181b0f34… 66cc5c95dcb24076f1f0942a6e27e9b9
```

### C3 — Controle de acesso por perfil *(T2, T4)*

| Ação | LEITOR | OPERADOR | ADMIN |
|---|:-:|:-:|:-:|
| Ver sensores, irrigação, previsões, ocorrências | ✅ | ✅ | ✅ |
| Registrar e corrigir ocorrências | | ✅ | ✅ |
| Gravar previsões no banco | | ✅ | ✅ |
| Aba **Segurança** (verificar integridade, ler o log) | | | ✅ |

A checagem é feita no servidor (`Usuario.pode()` em `farmtech/auth.py`) antes de cada formulário ou aba. Esconder um botão na interface não é a única barreira.

![Operador: sem aba Segurança](img/sec_03_operador_sem_aba_seguranca.png)

### C4 — Verificação de integridade dos registros por hash *(T3, T8 parcial)*
- Cada registro de **LEITURA, ACIONAMENTO_IRRIGACAO, OCORRENCIA e PREVISAO** recebe na gravação um selo `HASH_INTEGRIDADE = HMAC-SHA256(chave, conteúdo canônico)` (`farmtech/integridade.py`).
- Usamos **HMAC** (hash com chave secreta) em vez de um SHA-256 simples. Quem tem acesso ao banco, mas não à chave do `.env`, consegue alterar o dado e até recalcular um SHA-256 comum, mas **não consegue gerar um selo válido**.
- Edições legítimas pelo painel recalculam o selo e ficam no log com valor antigo → novo. Se o registro já estiver adulterado, **a edição é bloqueada** para não "lavar" a fraude com um selo novo.
- A verificação roda pelo painel (aba Segurança) ou pela linha de comando, com código de saída 1 quando há divergência, o que permite agendar no cron ou no CI.

**Demonstração da detecção** (`scripts/demo_adulteracao.py` faz `UPDATE` direto no banco, como um invasor faria):

```
$ python -m scripts.demo_adulteracao adulterar
Ocorrência 1: gravidade 3 -> 1 (observação trocada)      ← praga "Alta" escondida
Leitura 44064: valor 45.64 -> 88                          ← umidade falsificada

$ python -m scripts.verificar_integridade
== Registros selados (HMAC-SHA256) ==
  leitura                    44064 registros  ADULTERADO -> ids [44064]
  acionamento_irrigacao        769 registros  OK
  ocorrencia                    51 registros  ADULTERADO -> ids [1]
  previsao                     276 registros  OK
== Trilha de auditoria (cadeia de hash) ==
  log_seguranca                 72 eventos    OK
== Artefatos do modelo (SHA-256 x MODELO_ML) ==
  classificador_irrigacao.joblib   OK
  regressor_umidade.joblib         OK

RESULTADO: FORAM DETECTADAS ALTERAÇÕES INDEVIDAS
(código de saída: 1)

$ python -m scripts.demo_adulteracao restaurar && python -m scripts.verificar_integridade
RESULTADO: ÍNTEGRO
```

![Detecção no painel](img/sec_04_adulteracao_detectada.png)

### C5 — Registro de eventos de segurança com cadeia de hash *(T3, T5)*
- `LOG_SEGURANCA` recebe: `LOGIN_OK`, `LOGIN_FALHA`, `LOGIN_BLOQUEADO`, `CONTA_BLOQUEADA`, `LOGOUT`, `SESSAO_EXPIRADA`, `USUARIO_CRIADO`, `OCORRENCIA_CRIADA`, `OCORRENCIA_ALTERADA` (com antes → depois), `PREVISAO_GERADA`, `VERIFICACAO_INTEGRIDADE` e `INTEGRIDADE_VIOLADA`.
- Cada evento guarda o hash do anterior (`HASH_ANTERIOR`) e um HMAC próprio (`HASH_REGISTRO`), formando uma **cadeia**. Apagar ou editar qualquer linha quebra a cadeia a partir dela:
```
$ sqlite3 data/farmtech.db "DELETE FROM log_seguranca WHERE id_log = 5"
$ python -m scripts.verificar_integridade
  log_seguranca                 72 eventos    CADEIA QUEBRADA a partir do id 6
```
- No Oracle, o DDL sugere conceder ao usuário da aplicação apenas `SELECT, INSERT` em `LOG_SEGURANCA` (append-only).

![Log e integridade OK](img/sec_05_integridade_ok_e_log.png)

### C6 — Integridade do modelo *(T6)*
O treino grava o **SHA-256 do `.joblib`** em `MODELO_ML.HASH_ARQUIVO`. O painel (`farmtech/modelo.carregar`) **só desserializa o arquivo se o hash conferir**. Caso contrário, mostra "Modelo bloqueado por falha de integridade" e não faz recomendação.

### C7 — Consultas parametrizadas *(T7)*
Todo acesso ao banco usa SQLAlchemy Core com *bind parameters*. Nenhuma entrada do usuário é concatenada em SQL. Os formulários limitam tamanho (observação ≤ 500 caracteres), domínio (listas fechadas de talhão, tipo, gravidade e origem, reforçadas por `CHECK` no banco) e datas (observação no futuro é rejeitada).

### C8 — Validação de faixa das leituras *(T8, parcial)*
Leituras fora da faixa física de `TIPO_SENSOR` são marcadas `FORA_FAIXA` e não entram no modelo nem nas médias do painel.

## 6. Recomendações (não implementadas nesta fase)

| ID | Recomendação | Ameaça |
|---|---|---|
| R1 | Publicar o painel atrás de um proxy reverso com **HTTPS/TLS** (Nginx/Caddy) e nunca expor a porta 8501 na internet | T9 |
| R2 | Usuário Oracle da aplicação com **privilégio mínimo** (GRANTs do DDL); senha do dono do schema só com o DBA | T3, T4 |
| R3 | **MFA** para o perfil ADMIN; rotação da chave HMAC com re-selagem controlada | T2, T1 |
| R4 | Autenticar o ESP32 (token/HMAC por dispositivo, MQTT com TLS) | T8 |
| R5 | Varredura de segredos no CI (gitleaks / GitHub secret scanning) e *branch protection* | T1 |
| R6 | Backups do Oracle com teste de restauração; verificação de integridade agendada diariamente | T3, T10 |
| R7 | Rate limiting no proxy e alertas (e-mail/Telegram) para `CONTA_BLOQUEADA` e `INTEGRIDADE_VIOLADA` | T2, T3 |

## 7. Limitações conhecidas
- Quem tiver **a chave HMAC e acesso ao banco** consegue forjar selos. Por isso a chave fica separada das credenciais do banco e deve ser restrita ao servidor do painel.
- A verificação **detecta** a adulteração, mas não a impede nem desfaz. A recuperação depende de backup (R6).
- A sessão do Streamlit vive na conexão do navegador: ao recarregar a página é preciso entrar de novo. Isso é intencional e mais seguro.

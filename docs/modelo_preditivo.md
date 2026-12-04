# Modelo preditivo de irrigação — relatório técnico

Código: [`ml/treinar_modelo.py`](../ml/treinar_modelo.py) · Atributos: [`farmtech/features.py`](../farmtech/features.py) · Regra da Fase 2: [`farmtech/regras.py`](../farmtech/regras.py)
Saídas: `ml/modelos/*.joblib` (modelos salvos), `ml/relatorios/metricas.json` e figuras em `ml/relatorios/`.

> Os números abaixo vêm do histórico gerado por `scripts/gerar_historico.py` (semente 42). Com o histórico real da Fase 3 do grupo, basta rodar o treino de novo: o relatório e as figuras são regenerados.

## 1. Pergunta que o modelo responde

Na Fase 2 a bomba seguia uma **regra fixa** no ESP32: liga se `umidade < 40%` **e** `5,5 ≤ pH ≤ 7,5` **e** há fósforo **ou** potássio. Essa regra olha apenas o instante atual.

O modelo responde: **"preciso irrigar agora?"** O rótulo `precisa_irrigar = 1` vale quando o solo **já está seco (< 40%) ou vai ficar seco em algum ciclo das próximas 3 horas**. Escolhemos **classificação binária (ligar/desligar a bomba)** porque é a decisão que o ESP32 executa. Como complemento, um **regressor** estima a umidade daqui a 3 h se a bomba ficar desligada; o painel mostra essa estimativa ao gestor.

### Por que este rótulo, e não "o estado da bomba"
Treinar para prever o estado histórico da bomba só faria o modelo copiar a regra da Fase 2, porque ela gerou esses dados. O rótulo precisa medir a **necessidade real de água**.

Também não usamos "o solo secou sem irrigação?": nos ciclos em que a regra ligou a bomba, não sabemos o que teria acontecido sem ela (dado contrafactual). O rótulo escolhido é **observável em todo o histórico**. Se a bomba ligou dentro da janela, foi justamente porque a umidade caiu abaixo de 40%, então a necessidade já está registrada nas leituras.

## 2. Preparação dos dados

| Etapa | O que foi feito | Resultado |
|---|---|---|
| Consulta | `LEITURA ⋈ SENSOR ⋈ TIPO_SENSOR` pivotada em uma linha por **talhão × ciclo horário**; estado da bomba vindo de `ACIONAMENTO_IRRIGACAO` | 11.016 ciclos (3 talhões × 3.672 h) |
| Fora de faixa | Valores fora da faixa física de `TIPO_SENSOR` (ex.: umidade 150%, pH 15,2) marcados `FORA_FAIXA` e tratados como ausentes | 216 leituras |
| Ausentes | Falhas de leitura (`AUSENTE`) | 680 leituras |
| Imputação | Umidade e pH: interpolação temporal de até 3 ciclos; P e K (variação lenta): último valor válido por até 24 ciclos; o restante, mediana dentro do pipeline | 0 umidades ausentes restantes |
| Atributos derivados | `delta_umid_1h`, `delta_umid_3h` (tendência), `hora_sin`/`hora_cos` (ciclo diário de evaporação), `bomba_ligada_ant` | — |

## 3. Correlação e seleção de atributos

![Correlação](../ml/relatorios/correlacao.png)

Correlação de Pearson com o alvo `precisa_irrigar`:

| Atributo | r | Selecionado? |
|---|---:|:-:|
| umidade | −0,628 | ✅ |
| bomba_ligada_ant | +0,190 | ✅ |
| delta_umid_3h | −0,185 | ✅ |
| hora_cos / hora_sin | −0,148 / −0,135 | ✅ (par cíclico) |
| delta_umid_1h | −0,144 | ✅ |
| pH | +0,040 | ❌ |
| fósforo | +0,035 | ❌ |
| potássio | +0,027 | ❌ |

Critério: `|r| ≥ 0,12`, com a umidade sempre mantida e a hora incluída como par seno/cosseno. Isso confirma a análise da Fase 3: **pH, P e K não explicam a dinâmica da água no solo**. Eles continuam no painel para o manejo nutricional, mas ficam fora da decisão de irrigar.

**Ablação:** um Random Forest treinado com *todos* os 9 candidatos atinge acurácia de 0,928 e F1 de 0,841 na validação cruzada, o mesmo desempenho do conjunto reduzido. A seleção não perde informação e deixa o modelo mais simples.

## 4. Algoritmos e validação cruzada

Divisão **temporal**: treino até 31/10/2026 07h (8.796 amostras) e **teste** de 31/10 a 30/11 (2.202 amostras). Dentro do treino usamos `TimeSeriesSplit` com 5 dobras. Cada dobra treina no passado e valida no futuro; o embaralhamento aleatório vazaria informação entre horas vizinhas.

![CV](../ml/relatorios/cv_comparacao.png)

| Algoritmo | Acurácia (CV) | F1 classe "irrigar" (CV) | Acurácia balanceada |
|---|---:|---:|---:|
| Baseline (classe majoritária) | 0,652 ± 0,225 | 0,080 | 0,500 |
| Regressão Logística | 0,921 ± 0,032 | 0,825 | 0,880 |
| Árvore de Decisão (prof. 6) | 0,922 ± 0,023 | 0,822 | 0,877 |
| Random Forest | 0,927 ± 0,024 | 0,839 | 0,888 |
| **Gradient Boosting** ✅ | **0,928 ± 0,023** | **0,842** | 0,887 |

**Justificativa da escolha.** O **Gradient Boosting** teve o melhor F1 e a melhor acurácia, com a menor variação entre dobras. Escolhemos pelo **F1 da classe "irrigar"** porque as classes são desbalanceadas (29% de "irrigar" no treino) e o erro mais caro é deixar de irrigar um solo que vai secar. O ganho do boosting vem de capturar relações **não lineares**: a mesma umidade de 44% pede ação ao meio-dia e não à meia-noite, e a regressão logística só separa isso de forma linear. A diferença para Random Forest e Regressão Logística é pequena. A Regressão Logística seria uma alternativa mais interpretável se o grupo preferir.

## 5. Teste e comparação com a regra fixa da Fase 2

![Comparação](../ml/relatorios/comparacao_regra_fase2.png)

| Decisão (conjunto de teste, 2.202 ciclos) | Acurácia | Precisão | Recall | F1 |
|---|---:|---:|---:|---:|
| **Modelo (Gradient Boosting)** | **0,898** | 0,889 | **0,856** | **0,872** |
| Regra fixa da Fase 2 | 0,736 | 1,000 | 0,350 | 0,518 |
| Só "umidade < 40%" (sem pH/P/K) | 0,781 | 1,000 | 0,460 | 0,630 |

| Modelo | Regra da Fase 2 |
|---|---|
| ![](../ml/relatorios/matriz_confusao_modelo.png) | ![](../ml/relatorios/matriz_confusao_regra.png) |

Leitura dos resultados:
- A regra **nunca irriga sem necessidade** (precisão 1,0), mas **perde 582 dos 895 momentos** em que o solo precisava de água. Em **483** deles a umidade ainda estava ≥ 40% e caiu abaixo do limiar em menos de 3 h: a regra só olha o presente e não antecipa. Em **99** o solo já estava seco, mas a regra foi bloqueada por pH/P/K fora da condição (comum no T3, café, com pH próximo de 5,5).
- O modelo antecipa a secagem a partir da tendência e da hora do dia. O recall sobe de 35% para 86%, em troca de 96 alarmes falsos (irrigações talvez desnecessárias).
- Por talhão, a acurácia do modelo fica entre 0,886 e 0,905, contra 0,708 a 0,757 da regra.

**Regressão complementar (umidade em 3 h):** Ridge teve o menor RMSE na CV (6,37 p.p., contra 7,05 do Random Forest e 7,02 do HistGB). No teste, **RMSE = 5,57 p.p.**, contra 6,31 da previsão ingênua de persistência ("vai ficar igual"). O ganho é modesto: a maior parte do erro vem de chuvas, que nenhum sensor da fazenda antecipa.

![Regressão](../ml/relatorios/regressao_real_x_prevista.png)

## 6. Limitações do histórico

1. **Viés de seleção:** a bomba seguia a regra da Fase 2, então o histórico quase não tem exemplos de solo seco *sem* irrigação com pH na faixa. O modelo aprende pouco sobre esses casos.
2. **Sem dados de clima:** chuva, temperatura e radiação não são medidas. A hora do dia é só um substituto da evaporação. Integrar uma API meteorológica é o próximo passo natural.
3. **Período curto e uma única estação seca→chuvosa** (jul–nov). O teste (novembro, mais chuvoso) tem 41% de "irrigar", contra 29% no treino. O modelo precisa ser retreinado a cada safra.
4. **Rótulo definido por limiar fixo (40%)** para todas as culturas. A tabela `CULTURA` já guarda faixas ideais por cultura e permite limiares específicos.
5. **Ruído de sensores baratos** (DHT22/LDR) e imputação: perto de 40% o rótulo pode trocar só por ruído de ±1 p.p.
6. **Dados de demonstração:** os números aqui vêm do histórico simulado. Os resultados reais dependem do histórico da Fase 3 do grupo.
7. Um falso negativo (não irrigar) custa mais que um falso positivo. Baixar o limiar de decisão (`limiar_decisao` no `.joblib`) troca precisão por recall, se o gestor quiser.

# Projeto no Oracle SQL Developer Data Modeler

O modelo físico é mantido em código (`farmtech/db.py`) e exportado como DDL Oracle em
`database/ddl/farmtech_oracle.sql`. O projeto `.dmd` do Data Modeler é gerado a partir desse DDL,
o que garante que o diagrama e o banco usado pela aplicação são iguais.

> ⚠️ O arquivo `.dmd` (e a pasta de mesmo nome que o acompanha) só pode ser criado pelo próprio
> Data Modeler. Siga os passos abaixo uma vez e faça commit do resultado nesta pasta.

## Passo a passo (SQL Developer Data Modeler 23.x / 24.x)

1. Regenere o DDL, se `farmtech/db.py` mudou:
   `python database/gerar_ddl.py`
2. Abra o Data Modeler → **File › Import › DDL File** → selecione
   `database/ddl/farmtech_oracle.sql` → banco **Oracle Database 19c** → **Next** até **Finish**.
   O *Relational Model* aparece com as 14 tabelas, PKs, FKs, UNIQUEs, CHECKs e os comentários.
3. **Modelo lógico/MER:** no Relational Model, clique em **Engineer to Logical Model** (botão `<<`)
   → **Engineer**. As tabelas viram entidades e as FKs viram relacionamentos 1:N. PLANTIO pode
   ser exibida como entidade associativa (N:N entre TALHAO e CULTURA).
4. Ajuste o layout (**Diagram › Auto Layout**) e, no logical model, use a notação
   **Barker** ou **Bachman** (*View › Notation*), como nas aulas.
5. Salve o projeto: **File › Save As** → `database/data_modeler/farmtech_fase4.dmd`
   (é criada também a pasta `farmtech_fase4/`; versione as duas).
6. Exporte as imagens: clique com o botão direito no diagrama → **Print Diagram › To Image File**
   (PNG) e **To PDF File**. Salve como:
   - `database/data_modeler/der_relacional.png` / `.pdf`
   - `database/data_modeler/mer_logico.png` / `.pdf`
7. Dicionário de dados pelo Data Modeler (opcional, complementa `docs/dicionario_dados.md`):
   **File › Reports** → *Tables* → formato HTML/PDF.

## Prévia sem o Data Modeler

`python database/gerar_diagramas.py` gera, com Graphviz, `docs/img/mer_conceitual.(png|pdf)` e
`docs/img/der_modelo_logico.(png|pdf)` a partir do mesmo modelo, útil para o README e para revisar
mudanças em pull requests.

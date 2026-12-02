# Snowball de exatamente uma camada

O snowball parte somente de `selected_works` de uma ordenação v2 persistida. A coleta congela cada `work_id` e seus `selected_version_ids`, junto dos hashes da execução e da ordenação. Candidatos da fila, itens incertos e obras meramente recuperadas não viram sementes.

## Comandos públicos

A partir de qualquer diretório, aponte `PYTHONPATH` para a raiz do plugin efetivamente carregado:

```text
PYTHONPATH="<raiz-do-plugin>" python -m academic_research.snowball collect \
  --workspace <diretório> --study <study_id> --run <run_id> \
  --protocol <snowball-protocol.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.snowball select \
  --workspace <diretório> --study <study_id> --run <run_id> \
  --snowball <snowball_id> --input <complementos.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.snowball show \
  --workspace <diretório> --study <study_id> --run <run_id> \
  --snowball <snowball_id>
```

O módulo expõe `main(argv=None)` e `add_commands(subparsers)` no parser central já integrado.

## Protocolo e aquisição das listas

O protocolo v1 informa `snowball_id`, `case`, `run_id`, `run_sha256`, `ranking_id`, `ranking_sha256`, `routes` e, quando necessário, `resolutions`. Há exatamente uma rota por par de semente e versão congeladas.

As rotas são configuradas por estudo:

- `http_json` executa uma consulta GET cuja chave recebe DOI, `work_id` ou `version_id` da semente. O descritor registra endpoint, `allowed_origins`, parâmetros fixos, cabeçalhos não sensíveis, limites, paginação e mapeamento desse transporte. Cada página recebe snapshot bruto. O runtime não contém lista de provedores;
- `local_json` lê uma lista observada, conferindo o SHA-256 e preservando uma cópia bruta. `location`, `observed_at`, `completeness` e `limitation` descrevem o documento e a extensão examinada;
- `pending` registra a localização esperada e o motivo pelo qual a lista ainda não pôde ser examinada.

`mapping.items_path` aponta para a lista. `mapping.fields.raw_text` é obrigatório; DOI, título, idioma, ano, espécie de versão, URL de publicação e localizador são opcionais. Uma entrada malformada vira pendência individual e não oculta as demais. Toda referência válida conserva texto literal, posição, localizador, semente, versão e snapshot de origem.

Paginação `none`, `page`, `offset` ou `cursor` tem limite explícito. Página vazia, ausência de cursor seguinte, ciclo, limite e falha permanecem estados distintos. Concluir uma rota só significa que o auxiliar percorreu o descritor configurado; não certifica que o serviço ou documento expôs a bibliografia completa.

## Identidade e versões

DOI observado produz identidade estável e reutiliza `work_id` já presente na coleta multibase. Sem DOI, não agrupe por título. Uma resolução explícita aponta a semente, a versão e a posição da entrada; declara:

- `status`: `resolved`, `ambiguous` ou `unresolved`;
- `identity.scheme` e `identity.value`, como ISBN ou identificador de repositório;
- `target`: obra e versão já conhecidas ou identidade externa com espécie de versão e idioma;
- `evidence`: caminho, SHA-256 e localizador que sustentam a ligação;
- `reason`: fundamento da resolução ou da pendência.

Entradas com a mesma identidade explícita podem ser cruzadas entre sementes. A contagem de sementes é frequência dentro do corpus e `external_impact` permanece desconhecido. Não escolha silenciosamente entre candidatos e não fabrique página oficial. DOI, URL de publicação ou repositório oficial e versão obtida continuam estados separados.

## Uma camada e seleção de complementos

`collection.json` contém sementes congeladas, relatórios das rotas, ocorrências, arestas semente→referência, grupos comuns, candidatos e pendências. `expanded_seed_work_ids` contém apenas as sementes iniciais. `not_expanded_work_ids` registra obras descobertas; nenhuma rota pode apontar para elas.

A avaliação de complementos cobre todos os candidatos e registra pergunta, argumento, origem da avaliação e, para cada item:

- `decision`: `selected`, `uncertain` ou `discarded`;
- `role`: `conceptual`, `methodological`, `empirical`, `counterpoint` ou `other`;
- `priority`: `core`, `counterpoint`, `update` ou `complementary` somente para item selecionado;
- versões somente quando selecionado;
- razão, IDs das referências examinadas e nota de que frequência local não determina relevância ou impacto.

O julgamento é feito pela skill sobre o material disponível. O auxiliar não pontua, não busca palavras e não declara uma obra indispensável. A seleção produz `manifest.json`; seus complementos entram em `selected_works` com `selection_origin: snowball_complement`, prioridade, função, fundamento e referências examinadas, e permanecem em `not_expanded_work_ids`.

O corpus PDF/Markdown deve consumir somente `manifest.selected_works`, preservando `work_id`, `selected_version_ids`, `selection_origin`, `canonical_reference` e `source_reference_ids`. Candidatos incertos e referências não resolvidas permanecem fora da seleção até que sua identidade e decisão sejam registradas. O contraste posterior usa o próprio manifesto, seu hash, a mesma execução e a união das sementes com os complementos selecionados.

## Retomada e limites

Falhas parciais preservam rotas bem-sucedidas e reexecutam apenas a rota alterada ou falha. Uma primeira tentativa interrompida antes de publicar `collection.json` é movida integralmente para um caminho interno `interrupted-*`; a próxima execução cria a coleta canônica sem apagar os arquivos parciais. Se a retomada mudar a coleta depois de uma seleção, uma nova `selection_id` produz outro manifesto: a versão anterior fica em `manifests/` e o `manifest.json` canônico passa a apontar para a avaliação vigente. Reutilizar a mesma `selection_id` com outra coleta ou avaliação é recusado. `show` reconfere hashes da execução, ordenação, sementes, snapshots e evidências de resolução.

O auxiliar prova identidade, integridade e estados registrados. Não certifica exaustividade bibliográfica, relevância, qualidade, influência, autenticidade humana, origem oficial ainda não verificada ou execução de serviço alegada em metadados.

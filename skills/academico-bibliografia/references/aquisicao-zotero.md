# Contrato de aquisição e Zotero

Use este contrato após a seleção bibliográfica. A busca e o download percorrem todas as fontes disponíveis na internet com as ferramentas do host, registrando para cada obra a origem efetiva, a versão obtida ou a falha técnica real. O módulo ingere arquivos locais, executa as modalidades de URL direta previstas no schema, mantém exportação BibTeX e reconcilia resultados Zotero conduzidos pelo host. Delimite biblioteca e coleção antes de qualquer escrita no Zotero; o módulo não acessa biblioteca pessoal por conta própria nem executa chamadas Zotero em Python.

## Comandos públicos

Execute o módulo a partir da raiz do plugin:

```text
python -m academic_research.acquisition run \
  --workspace <diretório> \
  --study <study_id> \
  --input <lote.json>

python -m academic_research.acquisition show \
  --workspace <diretório> \
  --study <study_id> \
  [--batch <batch_id>]
```

O módulo também expõe `main(argv=None)` e `add_commands(subparsers)`. O wrapper registra o grupo `acquisition`; não altere o parser durante uma aquisição.

## Lote

O documento de entrada tem `schema_version: 1`, `batch_id`, `case`, `policy`, `zotero` e `works`.

`policy` registra:

- `authorized: true`, campo técnico legado exigido pelo schema;
- `destination`, caminho relativo à pasta do estudo;
- `allowed_routes`, lista técnica única e ordenada formada por `existing_attachment`, `open_publication`, `repository`, `authorized_manuscript` e `authenticated_institutional`;
- `max_attempts_per_route`, entre 1 e 5;
- `direct_http`, quando houver URL, com `allowed_origins`, `max_bytes` até 100 MiB, `timeout_seconds` até 60 e `max_redirects` até 5;
- `library.library_key` e `library.collection_key`;
- `zotero_write_authorized`, decisão explícita para o destino informado. `false` permite
  busca, leitura e reconsulta, mas veta criação, inclusão em coleção, anexo e qualquer
  outra mutação Zotero, inclusive em item já existente.

Uma rota tem `kind`, `status`, `origin`, `retrieved_at` com fuso e `access_type`. `status` aceita `available`, `unavailable` ou `failed`. Uma rota disponível escolhe exatamente uma entrada:

- `source_path`, arquivo local absoluto;
- `url`, somente em `open_publication` ou `repository` e dentro de `direct_http.allowed_origins`;
- `controlled_response`, somente em caso sintético, com `status: 200`, `media_type: application/pdf` e `body_path` absoluto.

Esses nomes são tipos técnicos do schema e não delimitam as fontes pesquisadas. Um arquivo obtido por API, conector, navegador ou qualquer outra fonte da internet pode ser entregue ao módulo como `source_path` sob o tipo técnico neutro `existing_attachment`, sempre com `origin`, `retrieved_at`, `access_type` e versão correspondentes à obtenção real.

`controlled_response` lê uma fixture local e recebe transporte `controlled_fixture`; não representa download ou resposta remota. URL executa GET HTTP/HTTPS real, sem credenciais embutidas, limita resposta, timeout e redirecionamentos às `allowed_origins` declaradas para esse transporte e registra URL pedida/final, status, tipo, bytes, horário e contagem de redirecionamentos. Esses controles pertencem ao cliente HTTP do módulo; obtenções feitas por outras ferramentas entram por `source_path`. `authenticated_institutional` disponível exige `authenticated_session_observed: true`; esta marca conserva uma observação, sem criar ou simular autenticação.

Cada entrada de `works` contém:

- `work_id`, `study_key`, `version_key`, `title`, `authors`, `year` e `importance`;
- `identifiers` com exatamente `doi`, `library_key`, `item_key` e `citekey`; DOI e item podem ser `null`, enquanto biblioteca e chave bibliográfica são obrigatórias;
- `expected_document` com `media_type: application/pdf`, título e DOI compatíveis com a obra;
- `routes` na ordem registrada.

`study_key` reúne versões da mesma obra. `version_key` mantém seus arquivos distintos. A `library_key` seleciona o destino, `item_key` identifica um item Zotero e `citekey` identifica a entrada exportada; nenhum desses campos substitui o outro.

## Modos Zotero

`zotero.capability_observation` registra `observed_at`, `method` e `tools`. Cada ferramenta observada informa `name` e os nomes de `parameters`; documentação ou nome de plugin não conta como ferramenta exposta.

`zotero.mode` aceita:

- `not_executed`: nenhuma operação de biblioteca; mantém arquivos, exportação e estado `partial_zotero_unavailable`;
- `controlled_simulation`: somente para `case` iniciado por `synthetic_`; usa `simulation.library_path` para um JSON identificado como `synthetic_zotero_library`.
- `host_observed_receipts`: o agente conduz chamadas pelas ferramentas efetivamente expostas no host e fornece ao auxiliar uma lista cumulativa de recibos. Python apenas valida, registra e reconcilia os resultados observados.

A simulação pode declarar `fail_after_item_creation_once` com IDs de obras. Isso injeta, uma vez, a fronteira parcial usada para provar reconciliação na retomada. É um mecanismo determinístico de teste, não evidência independente de modelo ou comportamento do Zotero.

### Recibos conduzidos pelo host

Cada recibo de `host_observed_receipts` informa `receipt_id`, `work_id`, `operation`, `observed_at`, `status`, `scope`, `result` ou `error` e `evidence`. Operações Zotero também trazem `tool`; `resolve_ambiguity` traz `evidence.source: researcher_decision_record` e nenhuma ferramenta. `scope` deve coincidir exatamente com biblioteca e coleção autorizadas. `tool.name` deve constar do inventário e as chaves de `tool.parameters` devem ser subconjunto dos parâmetros observados; parâmetros desconhecidos não são preenchidos. Campos com aparência de credencial são recusados.

As operações tipadas são:

1. `search_candidates`, com chaves e metadados dos candidatos;
2. `resolve_ambiguity`, depois de decisão real referenciada, quando houver mais de um candidato;
3. `create_item`, somente após busca sem candidatos e escrita autorizada;
4. `reconsult_item`, confirmando item, título, DOI, chave bibliográfica e coleção;
5. `reconsult_attachment`, consultando os anexos do item antes de qualquer escrita e
   registrando `present`, versão e SHA-256 procurados; `attachment_key` identifica o
   anexo encontrado e é `null` quando a ausência foi observada;
6. `attach_document`, ligado à versão e ao SHA-256 adquirido, somente após ausência
   observada; uma nova `reconsult_attachment` confirma o efeito depois da escrita.

O host executa as chamadas. O auxiliar não contém endpoint ou payload Zotero genérico e não transforma o recibo em prova autenticada: ele confere esquema, escopo, ordem, prefixo imutável na retomada e `evidence.observation_sha256` do resultado tipado. `execution_boundary` registra `record_and_reconcile_only` e `not_authenticated_by_helper`. Recibos sintéticos continuam sendo prova controlada, nunca serviço Zotero real.

Um recibo fornecido não concede nem substitui autorização. Com
`zotero_write_authorized: false`, recibos de `create_item` ou `attach_document` são
recusados e o auxiliar nunca os propõe como `next_action`. Busca e reconsulta continuam
permitidas; estados como coleção ausente e anexo ausente permanecem explícitos, sem
ser convertidos em sucesso ou em ordem de escrita.

Se o anexo correto já existe, a consulta o reconcilia mesmo sem autorização de escrita
e sem fabricar recibo de mutação. Uma consulta que encontra a mesma versão com SHA-256
divergente bloqueia a operação como conflito; o auxiliar nunca sobrescreve esse anexo
silenciosamente. Ausência observada permite ordenar `attach_document` apenas quando a
escrita está autorizada. Depois de uma falha ou resposta perdida da anexação, a próxima
ordem é sempre consultar novamente: se o anexo aparecer, a retomada o reconcilia sem
segunda escrita; se continuar ausente, uma nova escrita pode ser ordenada dentro da
autorização. Recibos históricos completos com `attach_document` seguido da reconsulta
correspondente continuam aceitos. Mais de uma criação ou anexação bem-sucedida para a
mesma obra é rejeitada. Sem capacidade exposta, use `not_executed` e BibTeX, sem
adivinhar nomes de ferramenta, parâmetros, endpoint ou payload.

## Verificação e retomada

Para PDF, o verificador limitado confere assinatura, marcadores estruturais, término, ausência de criptografia no caso suportado, abertura com `pdfinfo`, presença de ao menos uma página e, quando examináveis, compatibilidade de `Title` e DOI. A execução registra o caminho do parser observado. Metadado ausente produz `metadata_compatibility: not_checked`, sem inferência pelo texto. Sem `pdfinfo`, abertura não é aprovada. Magic bytes ou marcadores isolados não bastam. Arquivo rejeitado vai para `quarentena` e não recebe estado de artigo compatível.

O lote persiste proveniência, data, acesso, SHA-256, tamanho, controles executados e estados separados de arquivo, item, metadados, anexo e exportação. A retomada usa o mesmo `batch_id` e o mesmo fingerprint de entrada. Ela reutiliza somente arquivo aprovado — nunca a quarentena —, limita tentativas, consulta antes de anexar, evita novo anexo idêntico e registra o histórico de estados. Conteúdo divergente no destino ou na mesma versão bloqueia a operação.

Uma correspondência é formada pela união de `item_key`, DOI e `citekey` dentro da biblioteca autorizada. Dois candidatos produzem `blocked_ambiguous`; o auxiliar nunca escolhe o primeiro. Um item único com metadados incompatíveis recebe `blocked_zotero_metadata` e não recebe anexo.

Os quatro identificadores pertencem a domínios distintos e não podem reutilizar o mesmo valor. Quando um `item_key` é informado, sua ausência produz `blocked_item_not_found`; o auxiliar não o substitui silenciosamente por um item novo.

O aviso da saída é parte do limite: controles estruturais não certificam validade científica, conteúdo, autenticidade ou compatibilidade integral. `controlled_simulation`, fixtures e recibos controlados não comprovam serviço real.

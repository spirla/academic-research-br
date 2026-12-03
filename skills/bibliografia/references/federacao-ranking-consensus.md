# Contrato multibase, ordenação e contraste

Contrato da pesquisa multibase integrada. Aquisição de obras já definidas e pesquisa pontual não precisam executar ranking, snowball e contraste. Quando usar esta CLI, cumpra seus vínculos e estados; prioridade por grupos pode ser entregue diretamente, sem forçar posições artificiais no ranking ordinal legado.

O contrato v2 complementa o registro bibliográfico v1. Ele não converte execuções antigas em pesquisas multibase. O módulo `academic_research.federation` cria artefatos próprios sob `estudos/<study_id>/federation/runs/<run_id>/` e preserva o snapshot do registro do estudo usado na abertura.

## Invocação

A partir de qualquer diretório, use a raiz do plugin efetivamente carregado, sem caminho pessoal ou instalação global:

```text
PYTHONPATH="<raiz-do-plugin>" python -m academic_research.federation run \
  --workspace <diretório> --study <study_id> --protocol <protocol.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.federation rank \
  --workspace <diretório> --study <study_id> --run <run_id> --input <ranking.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.federation contrast \
  --workspace <diretório> --study <study_id> --run <run_id> --input <contrast.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.federation show \
  --workspace <diretório> --study <study_id> [--run <run_id>]
```

O módulo também expõe `main(argv=None)` e `add_commands(subparsers)` usados pelo parser central já integrado.

## Protocolo configurável

O documento tem `schema_version: 2`, `protocol_id`, `case`, `study_context`, `criteria` e `sources`. `study_context` registra área ou objeto e pergunta. `criteria` versiona as dimensões `pertinence`, `examined_contribution_quality` e `contextual_influence`; ponderações podem ser nulas ou específicas do estudo.

Cada fonte tem ID e rótulo próprios, catálogo documental, rota e consultas PT/EN. O catálogo distingue proveniência oficial, comunitária ou não especificada; instalação observada, não observada ou não aplicável; conexão testada, não testada, falha ou com pré-requisito; documentação, data, licença e pré-requisitos. Esses campos registram o que foi observado, sem autenticar a origem da declaração.

As rotas aceitas são:

- `http_json`: GET executado pelo auxiliar em endpoint e `allowed_origins` declarados no protocolo, com nomes de parâmetros, cabeçalhos não sensíveis, timeout, limite de bytes, redirecionamentos e mapeamento; cada `Location` é conferido antes de o destino receber a requisição;
- `observed_json`: snapshot produzido por ferramenta exposta no host, ligado ao nome e aos parâmetros observados, data e SHA-256; o auxiliar copia e normaliza, mas não autentica o serviço;
- `browser`: snapshot bruto único coletado no navegador do pesquisador, com caminho, SHA-256, data, ferramenta, profundidade e desfecho por consulta; o auxiliar copia, valida e normaliza, sem abrir o navegador nem autenticar a coleta;
- `pending`: canal e motivo da pendência, repetidos em cada consulta planejada.

O runtime não contém nomes ou esquemas de provedores. Os exemplos Crossref, OpenAlex e Google Scholar ficam em `examples/bibliography/` e podem ser substituídos pelo protocolo de outro estudo. Cada consulta conserva texto, idioma, alvos de publicação, filtros e parâmetros. `pagination.kind` aceita `none`, `page`, `offset` ou `cursor`; o descritor informa parâmetro, início e passo, ou caminho do próximo cursor. Cada página recebe snapshot próprio. Página vazia, ausência de próximo cursor, limite atingido, ciclo e falha permanecem distintos. `max_pages` limita a coleta e não é apresentado como exaustão.

O relatório contém todas as fontes, tentativas, payloads brutos registrados, ocorrências e obras reconciliadas. Sucesso de uma consulta não oculta falha de outra. DOI idêntico reúne ocorrências sob um `work_id`; ausência de DOI conserva identidade por fonte e registro. `version_id` separa a versão e o idioma declarados. O helper não infere tradução ou publicação pelo título. A referência canônica guarda DOI e URLs reportadas, sempre pendentes de confirmação como editora ou repositório oficial. `download_url`, origem real e versão obtida continuam nulos: pertencem ao contrato de corpus, e o local efetivo de obtenção não muda a procedência bibliográfica.

`show`, `rank` e `contrast` revalidam o protocolo, o snapshot imutável do estudo e cada payload bruto pelo caminho, tamanho e SHA-256 registrados. Alteração de qualquer vínculo bloqueia a operação; o `run.json` isolado não basta para declarar reprodução íntegra.

## Google Scholar pela rota de navegador

Em estudo em português, o protocolo inclui uma fonte Google Scholar com rota `browser`, ao lado das fontes OpenAlex, Crossref e das demais indicadas. Suas consultas PT e EN repetem as das outras fontes, com textos distintos entre si.

### Protocolo da fonte

A rota contém:

- `channel`: canal observado, como `claude_in_chrome`;
- `max_pages`: profundidade por consulta, padrão `2`;
- `results_per_page`: `10`;
- `snapshot`: `path`, `sha256`, `collected_at` e `tool` do arquivo baixado, ou `null` quando nenhuma página foi visitada;
- `query_log`: uma entrada por `query_id`, com `pages_visited`, `completion`, `observed_at` e, quando houver pendência, `note`;
- `doi_resolutions`: lista de resoluções de DOI com correspondência forte, vazia por padrão.

`completion` aceita `depth_reached` (páginas visitadas iguais a `max_pages`), `results_exhausted` (a base não ofereceu próxima página), `blocked_captcha`, `blocked_verification` e `not_collected`. Bloqueio e não coleta exigem `note`. Página visitada exige `catalog.installation_status: observed_available` e snapshot. Sem ferramenta observada, a fonte usa `installation_status: not_observed`, `snapshot: null` e `not_collected` em cada consulta, e o relatório a mostra como `prerequisite_pending`.

### Snapshot bruto

O arquivo é uma lista JSON com um objeto por resultado, exatamente com estes campos:

| Campo | Conteúdo |
|---|---|
| `query` | texto da consulta, idêntico ao do protocolo |
| `page` | página, a partir de 1 |
| `position` | posição na página, de 1 a `results_per_page` |
| `title` | título exibido |
| `url` | link do título ou `null` |
| `byline` | linha de autoria, veículo, ano e domínio, sem interpretação |
| `snippet` | trecho exibido ou `null` |
| `cited_by` | número de "citado por" ou `null` quando ausente |
| `full_text_link` | link lateral de texto completo ou `null` |
| `cluster_id` | identificador do grupo de versões ou `null` |
| `collected_at` | data e hora com fuso |

O auxiliar recusa campo a mais ou a menos, consulta fora do protocolo, página além de `pages_visited`, posição repetida e hash divergente. Na execução, copia o arquivo para `raw/<source_id>/browser-snapshot.json`, e `show`, `rank` e `contrast` revalidam essa cópia.

### Coleta pelo navegador

1. Use esta rota subsidiariamente à pesquisa direta/nativa. Descubra as ferramentas de navegador realmente disponíveis no harness, confirme a conexão e registre a observação; não exigir um fornecedor específico.
2. Para cada consulta, abra `https://scholar.google.com/scholar?hl=pt-BR&q=<consulta codificada>` (`hl=en` na consulta EN) e, nas páginas seguintes, acrescente `start=10`, `start=20` até `max_pages`.
3. Em cada página, verifique antes da extração se há CAPTCHA, "não sou um robô" ou aviso de tráfego incomum. Havendo, registre a tentativa como falha técnica com consulta e página, preserve o que já foi acumulado e continue a coleta pelas demais fontes e ferramentas disponíveis.
4. Extraia o conteúdo observado pelas operações disponíveis na ferramenta do host. O exemplo de JavaScript abaixo é opcional e só vale se a API disponível oferecer essa operação. Pode-se acumular os resultados em artefato local em vez de `sessionStorage`. Preserve o estado da aba do pesquisador durante a coleta.
5. Espere alguns segundos, entre 5 e 10, antes de abrir a página seguinte ou a próxima consulta.
6. Ao final, baixe um único JSON com todos os resultados, mova-o para `estudos/<study_id>/federation/browser/`, calcule o SHA-256 e preencha a rota.

Extração de uma página, com `QUERY` e `PAGE` substituídos:

```javascript
const KEY = "scholar-snapshot";
const items = [...document.querySelectorAll("#gs_res_ccl_mid .gs_r.gs_or")].map((node, i) => {
  const link = node.querySelector("h3.gs_rt a");
  const links = [...node.querySelectorAll(".gs_fl a")];
  const cites = links.find(a => /[?&]cites=/.test(a.href));
  const citedBy = cites ? cites.innerText.replace(/\D/g, "") : "";
  const versions = links.find(a => /[?&]cluster=/.test(a.href));
  const fromParam = (a, name) => a ? new URL(a.href).searchParams.get(name) : null;
  const text = sel => node.querySelector(sel)?.innerText.trim() || null;
  return {
    query: QUERY, page: PAGE, position: i + 1,
    title: node.querySelector("h3.gs_rt")?.innerText.trim(),
    url: link ? link.href : null,
    byline: text(".gs_a"), snippet: text(".gs_rs"),
    cited_by: citedBy ? Number(citedBy) : null,
    full_text_link: node.querySelector(".gs_or_ggsm a")?.href || null,
    cluster_id: fromParam(versions, "cluster") || fromParam(cites, "cites"),
    collected_at: new Date().toISOString()
  };
});
const all = JSON.parse(sessionStorage.getItem(KEY) || "[]").concat(items);
sessionStorage.setItem(KEY, JSON.stringify(all));
all.length;
```

Download único ao final:

```javascript
const blob = new Blob([sessionStorage.getItem("scholar-snapshot")], {type: "application/json"});
const a = Object.assign(document.createElement("a"), {href: URL.createObjectURL(blob), download: "scholar-snapshot.json"});
a.click();
```

Confira no arquivo baixado a contagem por consulta e página contra o que a tela exibiu. Resultado sem título não entra; página visitada sem resultados conta em `pages_visited`.

### Normalização e identidade

Dentro do Scholar, a identidade do resultado é `cluster:<cluster_id>`; sem cluster, é o título normalizado (marcas iniciais como `[PDF]` e `[LIVRO]` removidas, acentos retirados, caixa unificada, pontuação convertida em espaço). O mesmo cluster ou o mesmo título normalizado em consultas PT e EN forma uma única obra. O título normalizado fica em `browser_result.normalized_title` para cruzamento assistido e nunca funde obras de bases diferentes por si.

A contagem "citado por" vira `citation_metric` com a data da coleta e o limite de comparação; `null` permanece desconhecido. `full_text_link` fica no resultado bruto e não preenche `download_url`.

### Resolução de DOI

Para unir um resultado do Scholar a obra de outra base, busque o registro em Crossref ou OpenAlex e compare título, primeiro autor e ano. Registre em `doi_resolutions` somente a correspondência forte:

```json
{
  "result_key": "cluster:<cluster_id> ou title:<título normalizado>",
  "doi": "10.xxxx/xxxx",
  "resolved_via": "<source_id ou base consultada>",
  "matched_record": "<identificador do registro correspondente>",
  "resolved_at": "<data com fuso>",
  "match": {"title": true, "first_author": true, "year": true}
}
```

`result_key` é o valor de `browser_result.result_key` de uma execução anterior com o mesmo snapshot. Qualquer campo `false` recusa o protocolo. Correspondência parcial fica fora da rota e volta como pendência de identidade. Com as resoluções registradas, execute nova coleta com o mesmo snapshot; a ocorrência do Scholar recebe `doi:<doi>` e se reúne à obra das demais bases.

### Cruzamento e contraste

`run.json` traz `cross_source_summary`: para cada fonte, ocorrências, obras, obras compartilhadas e exclusivas, e a lista de obras compartilhadas com suas fontes, sempre com `independent_confirmation: false`. Examine os exclusivos do Scholar e das demais bases pelos mesmos critérios, registre a ordenação em `rank` e deixe `selected` só para obra com decisão do pesquisador. Consulta bloqueada aparece com `blocked` ou `blocked_partial`, a fonte com `partial_pending` e a coleta com `complete_with_pending`.

## Ordenação

`rank` exige o `run_id`, o hash da coleta e a versão dos critérios. Há exatamente um item por `work_id`. Obra não excluída recebe posição única e contígua; obra excluída fica sem posição. Cada dimensão contém estado, fundamento e IDs das ocorrências examinadas. Influência registra métricas somente quando houver contagem, fonte, data, contexto e limite comparativo. Métrica ausente continua ausente. Acesso permanece dimensão separada.

Ordenação não é seleção. `selection_status` aceita `candidate_only`, `selected` ou `excluded`. Somente `selected` contém `selected_version_ids`, validados contra as versões daquela obra, e aparece em `selected_works`. Um candidato incerto na fila não vira semente nem autorização de corpus por silêncio.

A skill examina o material e redige a justificativa comparativa. O auxiliar valida referências e estados, sem concluir pertinência ou qualidade. `selected_works`, seus `work_id` e `selected_version_ids` são a interface mínima para o snowball e para o corpus PDF/Markdown; esses consumidores devem conservar os IDs, sem promover candidatos ou reclassificar versões silenciosamente.

## Contraste posterior

`contrast` exige artefato com SHA-256 e `layer_count: 1` produzido pelo snowball. Antes disso, a operação falha sem criar contraste. O artefato com hash de integridade registra capacidade Consensus observada, execução, falha ou indisponibilidade, coincidências, itens exclusivos de cada percurso e divergências. Toda coincidência traz `independent_confirmation: false`. Fixtures controladas usam `performed_controlled`, origem de avaliação `synthetic: true` e somente estudos sintéticos; nunca representam conexão real.

Cada exclusivo informa identidade explícita, tipo e idioma da versão, representação original ou tradução, extensão consultada, fundamento de identidade e referência canônica. A reconciliação usa identificador, nunca título: representações PT/EN da mesma obra e versão conservam um único `work_id` e `version_id`, enquanto o mesmo título com identificador diferente permanece outra obra. `exclusive_selection` contabiliza todas as identidades e repete a versão dos critérios da coleta; pertinência, contribuição/qualidade, influência contextualizada, acesso, funções e justificativa comparativa ficam explícitos. Somente `selected_exclusive_works` segue ao corpus.

Depois de registrar o contraste, incorpore a seleção suplementar no manifesto já aberto:

```text
PYTHONPATH="<raiz-do-plugin>" python -m academic_research.corpus additions \
  --workspace <diretório> --study <study_id> \
  --consensus-contrast <estudos/.../contrasts/<contrast_id>.json>
```

O consumidor revalida o caminho canônico, o hash do contraste, a coleta e o estudo, o manifesto real de uma camada, identidades, versões e decisões. A incorporação é idempotente, não promove exclusivos a sementes e não percorre suas referências. Candidatos `candidate_only` ou `excluded` não entram. Um JSON avulso, um contraste adulterado ou um artefato de outro estudo é recusado.

Os snapshots reproduzem o percurso registrado. APIs dinâmicas podem retornar conteúdo diferente em outra data; o helper não promete identidade futura do ranking nem certifica validade científica.

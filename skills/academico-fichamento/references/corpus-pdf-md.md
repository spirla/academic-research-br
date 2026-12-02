# Corpus local de PDF e Markdown

O módulo `academic_research.corpus` recebe somente obras e versões explicitamente selecionadas. Ele não consulta bases, não usa a lista de leitura como seleção, não baixa arquivos e não escreve no Zotero. A aquisição continua sob o contrato do módulo `academic_research.acquisition`; o cadastro do Markdown continua sob o contrato de fontes e fichamentos.

Execute a partir da raiz do pacote com o Python do ambiente do projeto:

```text
python3 -m academic_research.corpus <comando> ...
```

## Abrir o manifesto pela seleção congelada

```text
init --workspace <diretório> --study <id> --run <run_id> --ranking <ranking_id>
```

O comando confere o hash da coleta e do arquivo de ordenação. Apenas `selected_works` e seus `selected_version_ids` entram no manifesto; `reading_order` pode conter candidatos não selecionados e não alimenta o corpus. Cada versão selecionada aparece mesmo sem acesso, com estados separados para aquisição, PDF, Markdown, cadastro como fonte, qualidade e pendências. A posição, a classe e a justificativa de prioridade persistem; paywall ou falha de acesso não mudam a importância.

O arquivo fica em `estudos/<study_id>/corpus/manifest.json`. Uma repetição com a mesma seleção reutiliza o manifesto. Outra coleta ou outro hash de ranking é recusado para não trocar silenciosamente a base congelada.

## Incorporar complementos de uma camada

```text
additions --workspace <diretório> --study <id> \
  --snowball-manifest <estudos/.../snowballs/<id>/manifest.json>
```

O artefato deve estar ligado à mesma coleta e ordenação, ter hash válido e declarar exatamente uma camada. O corpus consome somente `selected_works`; candidatos, referências resolvidas e a ordem de leitura não são promovidos. Complementos exigem `selection_origin: snowball_complement` e presença em `not_expanded_work_ids`, registrando que a incorporação não abriu outra coleta de referências. Repetir o mesmo artefato não duplica obra/versão.

Depois do contraste posterior, o mesmo comando aceita exclusivamente o artefato canônico com hash de integridade produzido pelo módulo de federação:

```text
additions --workspace <diretório> --study <id> \
  --consensus-contrast <estudos/.../contrasts/<contrast_id>.json>
```

Somente exclusivos que passaram por seleção explícita sob a mesma versão de critérios entram. O consumidor revalida contraste, coleta, estudo, hashes e identidades; mantém a seleção inicial e os complementos do snowball, não promove o exclusivo a semente e não abre outra camada.

## Ingerir um PDF já adquirido

```text
ingest --workspace <diretório> --study <id> \
  --work <work_id> --version <version_id> --batch <batch_id> \
  [--language <idioma>] [--version-kind <tipo>] [--ocr-languages por+eng] \
  [--replace --reason "<motivo>"]
```

O lote deve conter exatamente o `work_id` e o `version_id` selecionados. O documento precisa estar fora da quarentena, ter abertura registrada e conservar o hash da aquisição. A referência canônica vem da seleção: DOI e página oficial confirmados permanecem bibliográficos; valores ainda não confirmados ficam em `pending_official_reference_verification`. O manifesto guarda em outro objeto a rota, a origem declarada, a URL solicitada e a URL final observada após redirecionamentos. Um espelho ou arquivo local nunca se torna página oficial por ter fornecido os bytes.

O PDF é copiado byte a byte para `corpus/pdf/` e nunca reescrito. A conversão trabalha página por página. `pdftotext` atende páginas com camada textual; somente páginas vazias acionam `pdftoppm` e Tesseract. Assim, a ausência de OCR não bloqueia um PDF textual. Para OCR, as ferramentas e todos os idiomas pedidos precisam estar observados. O Markdown usa UTF-8, marcador por página e ligação relativa de retorno ao PDF.

O perfil registra ferramentas, versões, opções e idiomas, sem caminho pessoal obrigatório. O nome do Markdown inclui parte do hash desse perfil. Repetir os mesmos bytes e perfil reutiliza o derivado; mudar o perfil cria outro arquivo, conserva o anterior no histórico e cadastra a nova derivação sem sobrescrever a antiga. Uma falha deixa diagnóstico e pendência no manifesto; a retomada pode reutilizar o PDF de mesmo hash. Arquivo preexistente divergente é preservado e bloqueia a operação; só a [substituição expressa](#substituir-o-pdf-de-uma-versão-já-ingerida) troca o PDF de uma versão já ingerida.

O Markdown gerado é cadastrado pelo auxiliar de fontes com derivação `pdf_to_markdown`, hash do PDF, hash do perfil e diagnóstico. Sem página vazia, a fonte entra como `full_text` com `access.evidence` do tipo `corpus_pdf_markdown`. Se alguma página continuar vazia, a extensão de acesso é registrada como `excerpt`. O fichamento posterior usa linhas do MD para conferir a passagem e `source_registration.return_to_pdf` para retornar ao PDF.

Uma conferência técnica posterior pode ser registrada sem atribuí-la ao pesquisador:

```text
review --workspace <diretório> --study <id> --input <revisão.json>
```

A revisão se liga aos hashes atuais de PDF e MD, identifica `reviewer.kind` como `model`, `researcher` ou `tool` e registra estado e nota para paginação, hierarquia, referências, tabelas, fórmulas, figuras e OCR. A estrutura conserva a atribuição informada, sem autenticar identidade ou julgamento. OCR realmente executado não pode ser marcado como não aplicável. Uma referência só passa a confirmada quando a revisão traz uma página oficial ou de repositório responsável marcada como conferida e um fundamento; DOI é preservado quando existir, mas sua ausência não invalida uma publicação oficial sem DOI. Informação incompleta ou URL apenas reportada continua pendente. HTTP ou HTTPS, isoladamente, não prova procedência.

A identificação da versão obtida é independente da referência bibliográfica oficial. Quando a seleção traz `version_kind: unspecified`, a ingestão útil pode preservar e converter o arquivo, mas conserva `version_identification` nas pendências e o corpus fica `incomplete`. `--version-kind` registra no máximo uma observação de aquisição; não resolve a identidade sem fundamento. A revisão pode acrescentar `obtained_version` com `status: confirmed`, um `kind` diferente de `unspecified` e `basis`, ficando ligada ao revisor atribuído. Se a confirmação estiver indisponível, use `status: confirmation_unavailable`, `kind: null` e o fundamento: a pendência permanece. A confirmação posterior conserva `version_id` e o histórico, e só permite `complete` quando nenhuma outra pendência restar.

`pagination` descreve apenas os marcadores produzidos a partir das páginas abertas pelo `pdfinfo`. Hierarquia e referências extraídas linearmente permanecem não verificadas; tabelas, fórmulas, figuras e OCR ficam pendentes de revisão técnica quando não forem comparados ao PDF. Uma pasta com todos os PDFs e MDs, mas qualquer revisão ou referência exigida pendente, recebe `files_complete_quality_pending`; qualquer selecionado sem PDF, MD ou cadastro mantém `incomplete`. O estado `complete` exige fidelidade registrada como verificada e nenhuma pendência; não é inferido da mera execução das ferramentas.

Use `show --workspace <diretório> --study <id>` para revalidar o hash do manifesto e dos artefatos atuais. O relatório separa o total selecionado, PDFs preservados, Markdown gerados, fontes cadastradas, qualidade verificada e versões pendentes.

## Substituir o PDF de uma versão já ingerida

```text
ingest --workspace <diretório> --study <id> \
  --work <work_id> --version <version_id> --batch <novo_batch_id> \
  --replace --reason "<motivo>"
```

Use quando o PDF preservado estiver errado ou incompleto e o documento correto já tiver sido adquirido em outro lote, com a mesma obra e versão. O lote passa pelas mesmas conferências da ingestão comum. Sem `--replace`, bytes divergentes continuam recusados com `Destino preexistente diverge e foi preservado`. Também são recusados, sem gravar nada: `--reason` sem `--replace`, `--replace` sem motivo, versão ainda sem PDF preservado e lote com os mesmos bytes do PDF vigente.

Nada é apagado nem sobrescrito. O PDF anterior permanece em seu caminho, de modo que o Markdown antigo e os fichamentos feitos sobre ele continuam apontando para os bytes de que derivaram. O novo PDF recebe o nome `<work_id>-<version_id>-<12 primeiros caracteres do hash>.pdf`, e o Markdown derivado leva esse mesmo radical antes do hash do perfil. No item do manifesto:

- `pdf_history` recebe o PDF anterior com `status: superseded`, caminho, hash, tamanho e o objeto `acquisition` que o trouxe, além de `replacement`: `recorded_at`, `reason`, `batch_id` (lote de origem do novo PDF), `previous_batch_id`, `previous_sha256`, `new_sha256`, `new_relative_path`, o Markdown e a fonte superados e `reviews_bound_to_previous_bytes`;
- o Markdown e o cadastro vigentes passam a `markdown_history` e `source_registration_history`, marcados com `superseded_cause: pdf_replacement`;
- `acquisition_attempts` registra a nova aquisição com `operation: replace` e `replaced_sha256`; um lote recusado durante a substituição também entra com `operation: replace`, sem rebaixar a aquisição vigente;
- a qualidade volta aos estados pendentes, e `pending` volta a conter `conversion_quality_review`, ao lado das pendências de referência e de versão que ainda existirem. As revisões anteriores permanecem em `reviews`, ligadas aos hashes antigos; a nova conferência usa os hashes atuais.

A saída do comando repete esse registro em `replacement`. O manifesto é regravado com novo `artifact_sha256`, e `show` revalida também os PDFs de `pdf_history`: se um deles sumir ou mudar, o manifesto deixa de validar. Se a conversão falhar depois da troca, o novo PDF já está preservado e a pendência fica registrada; retome com `ingest` sem `--replace` e o mesmo lote. A identificação da versão não é reaberta automaticamente, porque o lote precisa conter a mesma obra e versão; se os novos bytes suscitarem dúvida de versão, registre-a na revisão com `obtained_version`.

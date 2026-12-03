# Preparação e retomada do repositório do artigo

Use o wrapper central relocável, inclusive quando o diretório atual for o repositório do artigo:

```text
python <raiz-do-plugin>/scripts/academic-research repository-<operação> ...
```

Não use `pip` nem altere o perfil. O wrapper resolve o pacote pela própria raiz e preserva os códigos de erro e recibos JSON do módulo de repositório.

## Preparar

Resolva o destino na área persistente externa definida no núcleo acadêmico. A pasta de consulta do vault não é destino de `repository-prepare` nem diretório de execução.

Use `repository-prepare --destination <destino-autorizado> --scope-file <registro-json-da-abertura>`. O destino novo recebe Git local, sem remoto, commit ou publicação. A saída informa os arquivos e instruções que já existiam. Um destino não vazio que não seja a raiz de seu próprio repositório Git, um escopo diferente ou um arquivo gerado personalizado produz `needs_reconciliation` e código 3; nada é sobrescrito.

A repetição com o mesmo escopo é idempotente. `NOTAS-PESQUISADOR.md` e arquivos adicionais são manuais e permanecem intocados. `ESTUDO.md` e `retomada.md` são projeções do estado canônico; personalize por conciliação, sem editar silenciosamente a projeção.

A preparação cria `ESTADO.md` e `CHANGELOG.md` com modelo mínimo quando não existem e lista os criados em `manual_files_created`. Arquivo existente com esses nomes fica intacto; link simbólico ou pasta com esses nomes produz `needs_reconciliation`. Em repositório preparado antes desses arquivos, a repetição cria os ausentes, troca o `AGENTS.md` gerado e não personalizado pela versão que manda lê-los, informa `generated_files_updated` e devolve `status: completed`. `AGENTS.md` personalizado continua conflito.

## Estado e changelog do artigo

| Arquivo | Natureza | Atualização |
|---|---|---|
| `.academic-research/state.json` e `events.jsonl` | Registro canônico | Só por `repository-record` |
| `ESTUDO.md`, `retomada.md` | Projeções do registro | Regeneradas pelo auxiliar; não se editam |
| `ESTADO.md` | Manual-assistido | Atualizado em marco útil ou interrupção que exija retomada |
| `CHANGELOG.md` | Manual-assistido | Só acréscimo de entrada datada |

`ESTADO.md` descreve o presente para quem retoma sem ter participado da sessão anterior. Contém, nesta ordem:

1. Fase atual do estudo.
2. Feito: etapas e entregas concluídas.
3. Em andamento: o que começou e não fechou, com o ponto exato de parada.
4. Pendências e bloqueios, cada um com responsável (pesquisador, assistente ou serviço externo) e remissão.
5. Próximo passo concreto: ação, arquivo ou comando e condição para executá-lo.
6. Decisões vigentes, cada uma com remissão ao evento de `.academic-research/events.jsonl`, ao registro do estudo ou à nota do pesquisador que a contém.
7. Arquivos e artefatos principais, com caminho relativo e conteúdo.
8. Regras do pesquisador que valem para o estudo, com remissão à fonte.

Critérios de `ESTADO.md`: cada item é verificável no repositório; decisão sem registro vira pendência, não decisão; proposta da IA leva o rótulo de proposta; item superado sai do arquivo e a mudança entra no changelog. A data de atualização acompanha cada reescrita.

`CHANGELOG.md` registra o que foi feito em geral. Cada entrada leva a data como título de nível 2 e, se houver mais de uma sessão no dia, um subtítulo curto por sessão ou marco. Entram: fase concluída ou aberta, decisão de escopo ou de seleção tomada pelo pesquisador, artefato produzido com caminho, mudança de plano e sua razão. Não entram: troca de palavra, ajuste de parágrafo, correção de estilo ou numeração. Entradas anteriores não se editam; correção de entrada antiga entra como nova entrada.

Ao retomar, leia `ESTADO.md`, rode `repository-resume` e compare. Divergência entre os dois vira pendência e prevalece o registro canônico. Em marco relevante ou interrupção, registre eventos pendentes, atualize `ESTADO.md` e acrescente ao changelog somente a mudança relevante; não duplique fatos nas projeções regeneráveis nem crie uma entrada por ajuste local.

A preparação importa os eventos do registro do ticket 01 com seus IDs, ator e origem, acrescentando a procedência do artefato. Uma `assistant_question` que ainda está aberta permanece como pergunta registrada e pode receber `response --reply-to <id-original>`. Itens de `open_questions` do resumo continuam identificados como `derived_pending`: cada um recebe uma referência local própria, mas não é reatribuído ao pesquisador nem apresentado como pergunta efetivamente feita. Uma resposta explícita pode apontar a essa referência sem transformar a pendência derivada em fala humana retroativa. Cada proposta importada recebe um evento local distinto `derived_proposal`, com origem `model_derived`; seu ID permite registrar uma decisão ou discordância posterior por `--supersedes` sem fingir que a proposta foi uma fala observada.

## Registrar interações

Use `repository-record --destination <destino> --kind <tipo> --object <objeto> --text <texto>`. Acrescente conforme necessário `--context`, `--version-ref` e um ou mais `--source-ref`. Os tipos são:

| Tipo | O que registra | Efeito mecânico |
|---|---|---|
| `proposal` | Proposta formulada pela IA | Mantém sugestão aberta |
| `question` | Pergunta realmente formulada | Mantém pendência até resposta ligada |
| `response` | Resposta efetivamente recebida | Exige `--reply-to`; não cria decisão |
| `decision` | Decisão expressamente manifestada | Registra decisão; `--supersedes` pode substituir uma proposta |
| `disagreement` | Discordância expressa | `--supersedes` pode rejeitar uma proposta |
| `hypothesis` | Hipótese formulada pelo pesquisador | Conserva a formulação sem validá-la |
| `prior-ai-influence` | Influência anterior de IA informada | Conserva a informação sem fabricar origem anterior |
| `suspension` | Suspensão expressa | Mantém dúvidas e histórico |
| `derived-summary` | Síntese preparada pela IA | Não a promove a mensagem humana |

`--synthetic` é obrigatório na documentação e nos testes sempre que o evento não veio de uma interação humana real. Em uso real, invoque tipos atribuídos ao pesquisador somente depois da manifestação correspondente. Os campos de ator e origem registram o que foi informado ao auxiliar; não autenticam identidade nem certificam autoria, compreensão ou originalidade.

Uma resposta fecha somente a pergunta indicada e continua sem valer como decisão. Uma decisão que muda interpretação pode apontar à proposta anterior por `--supersedes`, preservando as duas versões e a atribuição.

## Retomar

Use `repository-resume --destination <destino>`. A operação é somente leitura e devolve escopo ativo, versão do estado, interpretação atual, versão ativa do manuscrito, decisões, sugestões abertas ou superadas, pendências, próxima tarefa e eventos. Não reconstrua respostas ausentes nem trate silêncio, nota manual ou conteúdo de fonte como autorização.

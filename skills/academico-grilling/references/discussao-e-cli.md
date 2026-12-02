# Discussões registradas e CLI

Para operação nova, fixe a política autorizada atual, consultando a orquestração. As matrizes e exemplos 1.x abaixo descrevem compatibilidade histórica; não autorizam substituir a seleção atual. No estudo, registre `model-policy` explícito; no roast avulso use `--reviewer-model`, `--reviewer-effort` e `--policy-text`.

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

O módulo funciona pelo próprio caminho, inclusive a partir de outro diretório:

```text
python <raiz-do-plugin>/academic_research/discussion.py <comando> ...
```

O módulo também pode ser chamado da raiz do plugin com `python -m academic_research.discussion`. `add_commands(subparsers)` reserva `discussion-open`, `discussion-record` e `discussion-resume` no parser central já integrado.

## Abrir sem reiniciar o estudo

```text
open --study-record <estudo/registro.json> --kind <grilling|debate> \
  --evidence-scope <idea_only|single_source|closed_corpus|open_research> \
  --object <questao-ou-ideia-literal> [--object-version <versao>] \
  [--source-note <fichamento-03.json>]... \
  --execution-file <execucao.json> --destination <pasta-nova>
```

`idea_only` não aceita fichamentos; `single_source` exige exatamente um; `closed_corpus`, ao menos dois; `open_research` pode começar com os materiais disponíveis e permanece `research_open_not_completed`. O estado não diz que uma busca aberta ocorreu ou terminou. Cada fichamento conserva `note_id`, `source_id`, hash da fonte e passagem; o auxiliar volta ao arquivo ingerido e confere hash, linhas e trecho literal. Apoio e interpretação continuam julgamentos acadêmicos.

O contexto do estudo importa a ideia, os eventos observados e a pergunta aberta do ticket 01. Esses itens não são reatribuídos nem convertidos em nova fala. A discussão fica fora da pasta do estudo e não modifica fontes, fichamentos ou registros.

## Execução e participantes

O arquivo de execução contém:

```json
{
  "schema_version": 1,
  "synthetic": false,
  "conductor": {
    "model": "claude-opus-5-5",
    "effort": "high",
    "session_id": "sessao-observada",
    "read_only": false,
    "transport_status": "observed",
    "evidence_path": "recibo-local.json"
  },
  "participants": [
    {
      "participant_id": "revisor-independente",
      "label": "Revisor independente",
      "role": "challenger",
      "context_kind": "independent_context",
      "model": "claude-opus-5-5",
      "effort": "high",
      "session_id": "sessao-independente",
      "read_only": true,
      "transport_status": "observed",
      "evidence_path": "recibo-independente.json"
    }
  ]
}
```

O exemplo abaixo preserva o contrato 1.x no Claude Code. Para nova operação, registre a política vigente, conforme a orquestração; não trate o default histórico como escolha atual. `discussion-open` lê a política vigente no registro indicado por `--study-record`: a última decisão `model_policy_decision`, registrada pelo pesquisador com `model-policy` (ver [contrato do registro](../../academico-projeto/references/registro-e-cli.md)), ou, sem ela, o padrão do plugin — condução e revisão no modelo do host em `high` (`modelo-do-host`, que aceita `claude-opus-5-5` e `gpt-6-astra`). Condução observada precisa ter o modelo e o esforço de `conductor`; todo contexto independente, observado ou indisponível, os de `reviewer`. Perfil retirado não abre discussão nova; discussão aberta sob o padrão anterior à 1.2 continua retomável. O estado guarda a política aplicada em `model_policy`, com a origem, e a retomada a confere contra o snapshot de abertura; decisão posterior no estudo não reescreve discussão já aberta.

Contexto independente usa `read_only: true`, sessão e recibo. Se o transporte independente falhar, use `transport_status: unavailable`, `session_id: null` e recibo da falha; não adicione substituto. Para papel no mesmo contexto, use `context_kind: simulated_role`, `transport_status: simulated` e deixe modelo, esforço, sessão e recibo nulos. Fixtures pré-escritas usam `synthetic: true` e conductor `not_executed_fixture`, sem alegar execução. Esses metadados e hashes são rastreáveis, mas o JSON não autentica pessoas nem prova sozinho a execução.

Sessões observadas de contextos distintos têm `session_id` distintos e recibo local. Um contexto `unavailable` não recebe posição, objeção ou outra contribuição: registre a limitação e a questão aberta como derivação do condutor, sem atribuí-las à sessão que não ocorreu.

## Registrar eventos efetivos

```text
record --session <pasta> --event-file <evento.json>
resume --session <pasta>
```

Todo evento usa o mesmo envelope:

```json
{
  "schema_version": 1,
  "session_id": "discussion-...",
  "synthetic": false,
  "kind": "objection",
  "actor": "participant",
  "origin": "model_derived",
  "text": "Objeção efetivamente apresentada",
  "participant_id": "revisor-independente",
  "reply_to": null,
  "source_refs": ["fichamento-..."],
  "relation_refs": ["event-da-posicao"]
}
```

No grilling, `assistant_question` registra a pergunta formulada e `researcher_response` registra a resposta realmente recebida com `reply_to` para a pergunta aberta. O auxiliar não cria a pergunta seguinte nem fala pelo pesquisador. `suspend` conserva a pergunta; uma manifestação posterior `resume` reativa a sessão sem inventar resposta.

No debate, uma `position` pode receber `objection`; cada `best_response` aponta à objeção examinada. `change_of_view`, `dissent` e `open_question` preservam revisão, divergência e pendência. Uma `summary` é derivada e precisa apontar em `relation_refs` aos eventos usados; não é transcrição. `suspend` e `resume` dependem de manifestação registrada do pesquisador. `close` pode conservar essa manifestação ou um julgamento `model_derived` de ganho suficiente, ligado por `relation_refs` aos eventos que o fundamentam; não o reatribua ao pesquisador. Não há quota de rodadas, críticas ou consenso.

`source_refs` usa os `note_id` efetivamente carregados. Com fontes, ligue afirmações empíricas à passagem pertinente. Sem fontes, deixe a lista vazia e limite-se a coerência, premissas e alternativas. `resume` revalida o snapshot imutável da abertura, fontes, fichamentos e recibos antes de devolver estado, pergunta aberta e dissensos. `study_progress` compara a versão atual e os artefatos do estudo com a abertura. Se o estudo avançou, a discussão histórica continua legível, mas a skill deve reconciliar objeto e escopo quando a mudança for pertinente antes de usar o diálogo como contexto atual.

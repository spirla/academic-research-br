# Auditoria final e CLI

O módulo acompanha o plugin e pode ser executado por caminho desde outro diretório:

```text
python <raiz-do-plugin>/academic_research/audit.py <comando> ...
```

Enquanto não houver integração central, a forma equivalente a partir da raiz é `python -m academic_research.audit`. Os comandos reservados por `add_commands(subparsers)` são `audit-prepare`, `audit-record` e `audit-resume`.

## Fixar a entrega

```text
prepare --revision <pasta-revisao-12> --delivery <arquivo-realmente-entregue> \
  [--scope-record <registro-escopo>] [--source-note <fichamento-03>]... \
  [--material argumento=<arquivo>] [--material references=<arquivo>] \
  [--format html=<html-convertido>] [--format pdf=<pdf-convertido>] \
  --packet-file <pacote-auditoria.json>
```

`delivery` pode ser uma cópia para a pasta de entrega, mas seus bytes precisam coincidir com a versão ativa da revisão. O pacote liga essa identidade à versão, ao estado da revisão, ao roast histórico, ao escopo e aos materiais fornecidos. Todos recebem caminho, tamanho e SHA-256. O auxiliar lê os contratos anteriores e não modifica nenhum deles.

O inspetor local reconhece HTML UTF-8 e registra a estrutura analisada e o hash do texto extraído do arquivo convertido. Ele exclui conteúdo de `script` e `style`, mas não usa navegador e não confere layout, paginação, fontes, quebras ou aparência. Seu limite é `not_visual_rendering`. Outros formatos ficam `not_inspected` com `unsupported_format`; examine o arquivo resultante com ferramenta apropriada ou preserve a pendência. Conferir o Markdown de origem não substitui essa inspeção.

## Registrar o julgamento

Prepare um JSON com o seguinte contrato:

```json
{
  "schema_version": 1,
  "audit_id": "audit-...",
  "synthetic": false,
  "consistency": [
    {
      "check_id": "question_summary",
      "status": "consistent",
      "basis": "Fundamento localizado",
      "artifact_refs": ["delivery", "scope"]
    }
  ],
  "changes": [
    {
      "change_id": "conclusao-v2",
      "kind": "substantive",
      "domain": "conclusion",
      "description": "Descrição da mudança examinada",
      "artifact_refs": ["delivery", "prior-review:manuscript"]
    }
  ],
  "reopenings": [
    {
      "reopening_id": "reabrir-alinhamento",
      "change_ids": ["conclusao-v2"],
      "target_type": "lens",
      "target_id": "question_conclusion_alignment",
      "basis": "Razão material para reavaliar esta lente"
    }
  ],
  "editorial_requirements": [
    {
      "requirement_id": "politica-ia",
      "status": "pending",
      "description": "Política do destino ainda não conferida",
      "source": null,
      "checked_at": null,
      "scope": null
    }
  ],
  "ai_use_declaration": {
    "status": "draft",
    "text": "Rascunho baseado nas operações registradas",
    "operation_refs": ["roast-...", "revision-evt-..."]
  },
  "limitations": ["Limite concreto da auditoria"]
}
```

`consistency` contém exatamente `question_summary`, `summary_argument`, `argument_conclusion`, `references_claims` e `associated_materials`. Cada item usa `consistent`, `concern` ou `not_examined`, fundamento e referências existentes. Esses estados são julgamentos produzidos conforme esta skill; o helper não os deduz por palavras.

Cada mudança `local`, `substantive` ou `new_evidence` aponta a artefatos e a ao menos uma reabertura. Tese, método, evidência central e conclusão exigem ao menos uma reabertura de lente. A lente pode vir do roast anterior ou ser nova e fundamentada; o registro distingue `previously_applied` de `new_for_current_change`. Entregas podem ser reabertas pelos papéis materiais presentes no pacote. O parecer anterior permanece `historical_only`.

Requisito editorial `verified` exige `source`, `checked_at` e `scope`; ausência ou conferência incompleta permanece `pending`. Referências da declaração de IA precisam existir em `operations`, mas o vínculo não autentica pessoas nem decide quais operações exigem declaração. A skill formula o texto conforme o uso efetivo e a política conferida.

Registre sem modificar as entradas:

```text
record --packet-file <pacote-auditoria.json> \
  --assessment-file <avaliacao.json> --destination <pasta-nova>
```

A saída contém `audit.json` e `audit.md`. O estado técnico `completed` significa que identidades, hashes e estados foram conferidos. `knowledge: pending` permanece quando há preocupação, item não examinado, reabertura, formato não inspecionado, requisito editorial ou declaração de IA pendente. Isso não autoriza submissão.

Se qualquer entrada ou o estado da revisão mudar entre `prepare` e `record`, o comando devolve código 3 e `needs_reconciliation`, sem gerar relatório. Falha de escrita remove o estágio da tentativa; uma repetição legítima usa o mesmo conteúdo em novo destino. `resume --record <audit.json>` revalida as entradas antes de mostrar o registro.

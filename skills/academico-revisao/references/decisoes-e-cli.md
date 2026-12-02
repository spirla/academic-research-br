# Contrato de decisões e aplicação

Uma mensagem inequívoca pode aceitar e autorizar um conjunto identificável de propostas. O agente traduz esse alcance em decisões e IDs internos, usando a manifestação efetivamente recebida; não pede enumeração manual nem nova autorização. Os comandos abaixo preservam original, escopo e histórico e não exigem conversas humanas separadas. Parecer externo pode receber aplicação direta e diff, sem inventar um roast do plugin.

O módulo funciona pelo próprio caminho a partir de qualquer diretório:

```text
python <raiz-do-plugin>/academic_research/revision.py <comando> ...
```

Na raiz do plugin, use `python3 -m academic_research.revision`. O módulo expõe `main()` e `add_commands(subparsers)`. O wrapper integrado usa `revision-open`, `revision-decide`, `revision-propose`, `revision-authorize`, `revision-apply` e `revision-resume`.

## Abrir a revisão

```text
open --roast-record <parecer-registrado.json> --destination <pasta-nova>
```

O registro vem de `academic_research.roast record`. A abertura confere o parecer, os achados, os caminhos, bytes e hashes dos artefatos e cria uma cópia local da versão 1 em `versions/000001.md`. O manuscrito e os materiais fornecidos permanecem intactos.

## Registrar manifestações por achado

```text
decide --revision <pasta> --finding-id <id> \
  --state <accept|reject|defer|request_alternatives|request_deeper|no_change> \
  --text <manifestação-efetivamente-recebida> [--synthetic]
```

Cada chamada acrescenta um evento `researcher_decision`, com `origin: reported_observation`, e preserva as manifestações anteriores. A marca organiza o histórico e não autentica a pessoa.

- `accept`: concordância com o achado, sem aplicação;
- `reject`: rejeição preservada;
- `defer`: decisão adiada;
- `request_alternatives`: pedido de outras propostas;
- `request_deeper`: pedido de aprofundamento;
- `no_change`: decisão de não modificar, sem versão fictícia.

## Registrar uma proposta

```text
propose --revision <pasta> --proposal-file <proposta.json>
```

Contrato do JSON:

```json
{
  "schema_version": 1,
  "review_id": "roast-...",
  "base_manuscript_version": 1,
  "base_manuscript_sha256": "sha256-da-versao-ativa",
  "synthetic": true,
  "summary": "descrição da proposta",
  "changes": [
    {
      "change_id": "mudanca-1",
      "finding_id": "achado-1",
      "start_byte": 10,
      "end_byte": 20,
      "replacement": "novo texto"
    }
  ],
  "associated_writes": [
    {
      "write_id": "bibliografia-1",
      "finding_id": "achado-1",
      "scope": "bibliography",
      "relative_path": "referencias.md",
      "expected_sha256": null,
      "content": "conteúdo autorizado"
    }
  ]
}
```

Os intervalos são offsets de bytes na versão ativa e não podem se sobrepor. `replacement` é UTF-8. A escrita associada usa `bibliography` ou `attachment`, caminho relativo confinado à raiz fornecida na aplicação e hash esperado: `null` exige destino novo; um hash exige conteúdo existente idêntico. Registrar a proposta não muda o manuscrito nem autoriza nada.

## Registrar a ordem delimitada

Prepare o JSON:

```json
{
  "schema_version": 1,
  "review_id": "roast-...",
  "proposal_id": "proposal-...",
  "base_manuscript_version": 1,
  "base_manuscript_sha256": "sha256-da-versao-ativa",
  "change_ids": ["mudanca-1"],
  "associated_write_ids": ["bibliografia-1"],
  "source_decision_event_ids": ["evt-da-decisao-accept"]
}
```

Então registre a manifestação:

```text
authorize --revision <pasta> --order-file <ordem.json> \
  --text <ordem-efetivamente-recebida> [--synthetic]
```

Todos os itens enumerados precisam apontar a achados cuja decisão mais recente seja `accept`; `source_decision_event_ids` corresponde exatamente a essas decisões. A ordem vazia é recusada. O comando apenas registra a autorização e seu alcance.

A versão e o hash da ordem precisam coincidir tanto com a proposta quanto com o manuscrito ativo. Depois que uma aplicação cria nova versão, a proposta anterior não pode receber uma ordem nova com offsets reaproveitados: prepare outra proposta sobre a nova base.

## Aplicar e conferir

```text
apply --revision <pasta> --authorization <event-id> \
  [--associated-root bibliography=<pasta-local>] \
  [--associated-root attachment=<pasta-local>]
```

O comando recalcula os hashes do manuscrito original, das evidências e do registro do parecer, além de conferir versão ativa, proposta, ordem e decisões atuais. Divergência retorna `needs_reconciliation` e não cria versão.

Somente `change_ids` e `associated_write_ids` da ordem são aplicados. Mudanças do manuscrito geram `versions/<n>.md` e `comparisons/<anterior>-<nova>.diff`; a versão anterior permanece. Escritas associadas registram escopo, caminho e hashes. Itens da proposta ausentes da ordem não são escritos.

As raízes associadas devem ficar fora da pasta da revisão e não podem resolver para o manuscrito original, o registro do parecer ou qualquer evidência de entrada. Dois itens, ainda que usem escopos ou caminhos aparentes diferentes, não podem resolver para o mesmo destino.

Uma falha de I/O devolve código 4 com `failed` ou `partial`, lista `completed` de resíduos que não puderam ser revertidos e `resumable: true`. Quando o rollback é completo, `completed` fica vazio e a versão ativa não muda. Use `resume --revision <pasta>` para consultar decisões, propostas, autorizações, aplicações e eventos antes de tentar novamente.

O auxiliar confere estrutura, identidade, hashes, alcance e estados. Ele não autentica manifestação humana, não decide se a proposta resolve o achado, não autoriza submissão e não aplica conteúdo ausente de uma ordem registrada.

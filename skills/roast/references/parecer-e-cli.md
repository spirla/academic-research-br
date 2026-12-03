# Contrato do roast acadêmico

Para operação nova, fixe a política autorizada atual, consultando a orquestração. As matrizes e exemplos 1.x abaixo descrevem compatibilidade histórica; não autorizam substituir a seleção atual. No estudo, registre `model-policy` explícito; no roast avulso use `--reviewer-model`, `--reviewer-effort` e `--policy-text`.

O módulo funciona diretamente pelo próprio caminho, inclusive quando o diretório atual contém apenas o manuscrito:

```text
python <raiz-do-plugin>/academic_research/roast.py <comando> ...
```

Na raiz do plugin, também pode ser invocado com `python3 -m academic_research.roast`. Ele expõe `main()` e `add_commands(subparsers)`; os nomes no wrapper integrado são `roast-prepare` e `roast-record`.

## Fixar a base da revisão

```text
prepare \
  --manuscript <arquivo-local> \
  --manuscript-version <rótulo-exato> \
  [--material <id>=<arquivo-local> ...] \
  [--study-record <estudos/<id>/registro.json>] \
  --packet-file <pacote.json>
```

Cada ID de material usa letras minúsculas, números, ponto, sublinhado ou hífen; `manuscript` é reservado. O pacote registra caminhos locais resolvidos, bytes e SHA-256. Ele não copia, edita, envia ou publica os artefatos. O pacote novo é exclusivo: não sobrescreve arquivo existente.

No roast avulso, informe juntos `--reviewer-model`, `--reviewer-effort` e `--policy-text` conforme a instrução vigente. Com `--study-record`, registre antes a política vigente no estudo e use seu snapshot. Contexto independente e leitura somente permanecem obrigatórios. A omissão de política explícita conserva o default da API 1.x apenas por compatibilidade; não é a orientação para novas execuções. Pacotes históricos continuam presos à configuração registrada. Esses valores no JSON não provam que a sessão ocorreu.

## Parecer produzido pela revisão

O arquivo de entrada de `record` é JSON UTF-8. Este esquema é ilustrativo; seus textos não são um parecer nem avaliação científica:

```json
{
  "schema_version": 1,
  "review_id": "roast-uuid-do-pacote",
  "synthetic": true,
  "execution": {
    "mode": "synthetic_fixture",
    "model": null,
    "effort": null,
    "session_id": null,
    "independent_context": false,
    "read_only": true
  },
  "design": "theoretical",
  "best_defense": {
    "text": "reconstrução da defesa mais forte",
    "artifact_refs": ["manuscript"]
  },
  "lenses": [
    {
      "id": "question_conclusion_alignment",
      "status": "applied",
      "justification": "por que e como a lente foi considerada"
    }
  ],
  "findings": [
    {
      "finding_id": "achado-1",
      "classification": "open_concern",
      "location": {
        "artifact_id": "manuscript",
        "locator": "seção ou parágrafo",
        "excerpt": "trecho localizado"
      },
      "basis": {
        "text": "fundamento verificável",
        "artifact_refs": ["manuscript"]
      },
      "consequence": "efeito acadêmico se a objeção sobreviver",
      "best_response": {
        "text": "melhor resposta encontrada no contexto",
        "artifact_refs": ["manuscript"]
      },
      "status": "withdrawn",
      "final_classification": null
    }
  ],
  "outcome": "no_relevant_failure",
  "limitations": ["limite observado da revisão"]
}
```

### Execução

Fixtures usam exatamente `synthetic_fixture`, com `synthetic: true`, modelo, esforço e sessão nulos, `independent_context: false` e `read_only: true`. Assim, JSON de teste não se apresenta como avaliação modelada.

Uma revisão efetivamente executada usa `synthetic: false` e:

```json
{
  "mode": "independent_model_review",
  "model": "claude-opus-5-5",
  "effort": "high",
  "session_id": "identificador-observável-da-sessão",
  "independent_context": true,
  "read_only": true
}
```

O auxiliar confere essa declaração contra a política, mas não autentica o provedor ou a independência.

### Lentes

O parecer enumera uma vez cada lente nuclear:

- `question_conclusion_alignment`;
- `method_inference`;
- `sources_counterpoints`;
- `contribution_dialogue`;
- `structure_clarity`;
- `attribution_transparency`.

`status` aceita `applied` ou `excluded`; ambos exigem justificativa. Lentes adicionais usam IDs locais descritivos, como `data_results_traceability`, quando pertinentes. O código confere presença, estado e justificativa; a seleção das lentes adicionais é julgamento da revisão, sem heurística lexical.

### Achados e objeções

`classification` aceita `demonstrated_failure`, `open_concern`, `interpretive_disagreement` ou `editorial_preference`. `status` aceita `sustained`, `withdrawn` ou `reclassified`. Um achado reclassificado informa a nova categoria em `final_classification`; nos outros estados, o campo é `null`. Para o resultado geral, um achado retirado não tem categoria efetiva, um sustentado conserva `classification` e um reclassificado usa `final_classification`. O Markdown mostra a categoria original e a efetiva quando houver reclassificação.

Localização, fundamento e melhor resposta apontam apenas a IDs do pacote. O trecho, o fundamento, a consequência e a resposta são obrigatórios. O auxiliar valida vínculos e estrutura, não decide se a localização, a inferência ou a crítica são academicamente corretas.

`outcome` aceita `no_relevant_failure` ou `issues_for_researcher`. O primeiro pode acompanhar lista vazia, objeções retiradas, preocupações, divergências ou preferências; não pode contradizer uma `demonstrated_failure` efetiva, inclusive quando ela resultar de reclassificação. Uma falha originalmente alegada e reclassificada como preocupação não bloqueia esse resultado. `issues_for_researcher` exige ao menos uma categoria efetiva. Não existe número mínimo de achados.

## Registrar sem aplicar

```text
record \
  --packet-file <pacote.json> \
  --report-file <parecer.json> \
  --destination <pasta-autorizada>
```

Antes de escrever, o comando recalcula bytes e hashes de todos os artefatos. Mudança exige novo pacote. A saída cria um registro JSON e uma projeção Markdown exclusivos, ambos ligados ao `review_id`. O registro conserva o hash dos dois arquivos de entrada e mantém os estados `application: not_authorized` e `submission: not_authorized`.

O comando não altera manuscrito nem materiais. O Markdown apresenta a melhor defesa antes dos achados, mostra lentes, estados, fundamento, consequência, melhor resposta e limites. A aplicação de mudanças pertence à etapa posterior e exige manifestação e autorização próprias do pesquisador.

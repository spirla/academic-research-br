# Contrato do mapa argumentativo

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

Execute o auxiliar a partir da raiz do plugin:

```text
python3 -m academic_research.argument argument-record \
  --workspace <diretório> --study <study_id> --argument-file <mapa.json>
```

O módulo também expõe `main()` e `add_commands(subparsers)` já integrados ao wrapper do plugin.

## Entrada

O arquivo é JSON UTF-8 com os campos abaixo. O exemplo é esquemático, não uma referência bibliográfica nem uma decisão do pesquisador.

```json
{
  "study_version": 1,
  "supersedes": null,
  "change": {
    "kinds": [],
    "reason": null,
    "source_event_ids": [],
    "reopen_record_ids": []
  },
  "question": {
    "text": "pergunta reconstruída",
    "attribution": "researcher_observed",
    "source_event_ids": ["evt-..."]
  },
  "design": {
    "text": "desenho efetivamente assumido ou proposto",
    "attribution": "model_proposal",
    "source_event_ids": []
  },
  "researcher_decisions": [],
  "intended_contribution": {
    "text": "contribuição ainda proposta",
    "attribution": "model_proposal",
    "source_event_ids": []
  },
  "claims": [
    {
      "claim_id": "afirmacao-1",
      "claim_type": "interpretation",
      "statement": {
        "text": "afirmação examinada",
        "attribution": "model_derived",
        "source_event_ids": []
      },
      "evidence": [
        {
          "note_id": "fichamento-...",
          "source_id": "fonte-...",
          "source_sha256": "hash registrado no fichamento",
          "support": "partial"
        }
      ]
    }
  ],
  "literature_comparison": {
    "examined_note_ids": ["fichamento-..."],
    "positions_and_methods": "comparação das posições e métodos efetivamente examinados",
    "counterpoints_and_limits": "contrapontos e limites que condicionam o alcance",
    "originality_status": "not_certified"
  },
  "objections": [
    {
      "objection_id": "alternativa-1",
      "best_alternative": "melhor explicação ou interpretação rival",
      "evidence": [],
      "effect_on_scope": "efeito da alternativa sobre o alcance",
      "could_change_conclusion": "evidência ou condição que poderia mudar a conclusão"
    }
  ],
  "sections": [
    {
      "section_id": "secao-1",
      "function": "função no conjunto",
      "main_claim_id": "afirmacao-1",
      "supporting_claim_ids": [],
      "development": "como desenvolver a afirmação e o apoio",
      "transition_to": null
    }
  ],
  "intended_conclusion": {
    "text": "conclusão proporcional pretendida",
    "attribution": "model_derived",
    "source_event_ids": []
  },
  "format": {
    "kind": "theoretical_essay",
    "rationale": "por que a estrutura corresponde ao estudo"
  }
}
```

`attribution` aceita `researcher_observed`, `model_proposal` ou `model_derived`. A primeira exige ao menos um evento existente cujo ator seja `pesquisador` e cuja origem seja `observed`. Todos os itens de `researcher_decisions` usam essa atribuição. A verificação organiza a trilha, mas não autentica a pessoa nem prova que o texto resume corretamente o evento.

`claim_type` aceita `source_position`, `interpretation`, `result`, `conclusion` ou `proposal`. Use `result` apenas para resultado produzido por um procedimento identificado; não converta interpretação de fonte em resultado do estudo.

Cada referência de evidência deve repetir exatamente identidade, hash e estado de apoio do fichamento. O fichamento de reconstrução (`purpose: author_reconstruction`) entra pelo mesmo contrato, com apoio `direct` referente à atribuição do passo ao autor; afirmação própria do artigo que vá além do autor usa fichamento de exame de afirmação sobre a mesma passagem. A escrita recusa depois a evidência cujo fichamento não seja de texto integral. `examined_note_ids` enumera os fichamentos usados no mapa. O auxiliar verifica esses vínculos e a cópia armazenada da fonte; não reavalia pertinência, apoio, método ou qualidade.

O roteiro exige ao menos uma afirmação, uma objeção ou alternativa e uma seção. Todas as afirmações participam de alguma seção. `format.kind` é livre porque o auxiliar não impõe IMRAD nem escolhe estrutura por disciplina.

## Revisões e reabertura

Uma revisão usa o mesmo contrato, com:

- `supersedes` igual ao `argument_id` ativo;
- `change.kinds` contendo uma ou mais opções entre `question`, `interpretation`, `evidence` e `researcher_decision`;
- razão explícita e o argumento anterior em `reopen_record_ids`;
- evento observado do pesquisador em `source_event_ids` quando a mudança decorrer de decisão atribuída a ele.

Mudança no conjunto de fichamentos exige `evidence`. O auxiliar cria um novo `argument_id`, marca a versão anterior como substituída no registro, acrescenta o evento de reabertura e conserva os arquivos anteriores. A classificação da mudança como substantiva vem do julgamento da skill e das manifestações registradas, não de heurística lexical.

Os mapas ficam em `estudos/<study_id>/argumentos/argumento-<uuid>.json`. O estado atual fica em `argumentos/registro.json`, e cada estado do histórico em `argumentos/versoes/<n>.json`.

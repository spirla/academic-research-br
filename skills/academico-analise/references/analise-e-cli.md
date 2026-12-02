# Contrato da análise e da CLI

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

O módulo opera diretamente e expõe `main()` e `add_commands(subparsers)` já integrados ao wrapper `scripts/academic-research`.

## Ordem pública

Execute a partir da raiz do plugin:

```text
python3 -m academic_research.analysis analysis-plan-record \
  --workspace <diretório> --study <study_id> --plan-file <plano.json>

python3 -m academic_research.analysis analysis-plan-revise \
  --workspace <diretório> --study <study_id> --plan-file <plano-revisado.json>

python3 -m academic_research.analysis analysis-result-record \
  --workspace <diretório> --study <study_id> --result-file <resultado.json>

python3 -m academic_research.analysis analysis-review-record \
  --workspace <diretório> --study <study_id> --review-file <revisao.json>
```

O primeiro comando cria `estudos/<study_id>/analises/registro.json`, sem criar outro cadastro de estudos, fontes ou resultados. Planos imutáveis ficam em `analises/planos/`, resultados em `analises/resultados/`, revisões em `analises/revisoes/` e estados do registro em `analises/versoes/`. O registro ancora o SHA-256 de cada plano; a leitura confere esse hash, e cada resultado conserva o hash da versão de plano que usou. Alterar diretamente um plano registrado invalida a continuação. Uma mudança legítima usa `analysis-plan-revise` e não apaga o plano nem os resultados anteriores.

## Plano inicial

O JSON contém exatamente:

- `schema_version: 1`, `study_version` e `supersedes: null`;
- `analysis_type`: `quantitative`, `qualitative` ou `mixed`;
- `question`, `design` e `unit_of_analysis`;
- `data_inputs`: uma ou mais referências de artefato;
- `data_dictionary`: uma referência de artefato, ou `null` em análise qualitativa cujos critérios já constam do plano;
- `exclusion_criteria`, `phase`, `plan`, `desired_outputs`, `permissions` e `specialists`.

Cada referência de artefato tem `artifact_id`, `relative_path` dentro do estudo, `sha256` e `version`. O auxiliar confere arquivo e hash no registro e novamente antes de aceitar um resultado.

`phase` aceita `exploratory` ou `confirmatory`. `plan` contém `methods`, `parameters`, `assumptions` e `selection_rule`. `permissions` registra `read_inputs`, `write_analysis_outputs`, `modify_inputs`, `apply_exclusions` e `send_to_additional_services`; a primeira versão recusa `modify_inputs: true` e nunca infere envio externo.

Cada item de `specialists` informa `skill`, `decision`, `availability`, `task` e `review_mode`. As skills admitidas são `analyze-data-quality`, `jupyter-notebooks`, `visualize-data` e `validate-data`. Disponibilidade declarada como verificada deve decorrer da inspeção local real. `validate-data` exige `read_only`. Se esse revisor estiver indisponível, use `decision: unavailable`, disponibilidade observada e depois `status: unavailable` no resultado. A análise local pode ser registrada sem fingir revisão; se a disponibilidade mudar, registre nova versão do plano antes de usar o especialista.

## Mudança de plano

Uma revisão repete o contrato do plano, aponta `supersedes` para o plano atual e acrescenta:

```json
{
  "change": {
    "reason": "razão explícita",
    "trigger": "evento que motivou a mudança",
    "timing": "before_results",
    "result_informed": false,
    "selection_basis": "data_quality",
    "affected_parts": ["parameters", "limitations"]
  }
}
```

`selection_basis` aceita `data_quality`, `methodological`, `feasibility`, `new_evidence` ou `researcher_decision`. `favorable_result` é recusado. Mudança informada por resultado exige `timing: after_results` e permanece exploratória.

## Resultado

O resultado aponta para o plano atual e enumera exatamente as entradas dele. Inclui:

- `execution`, `artifacts` e `transformations`;
- `quality_findings`, sempre com reparo proposto separado de `repair_applied: false`;
- `results`, `interpretations`, `limitations`, `uncertainty` e `claim_support`;
- `specialist_records`, com estado e escopo de cada especialista planejado.

Artefatos de saída repetem identidade, caminho, hash e versão e acrescentam `role`: `code`, `result_table`, `figure`, `environment`, `notebook`, ou `passages`. Resultados e achados apontam para esses IDs. Transformações apontam para entradas e saídas e registram quantas linhas foram excluídas; exclusão diferente de zero exige permissão já registrada, mas nunca altera o arquivo de entrada.

Para análise quantitativa, `execution.status` é `executed`, `exit_code` é zero e código e ambiente apontam para artefatos conferidos. `notebook` contém `status`, `artifact_id` e `reason`: `executed` exige artefato com papel `notebook`; `unavailable` ou `not_needed` exigem `artifact_id: null`.

Para análise qualitativa, `execution.status` é `model_interpretation`, sem comando, código ou exit code. Acrescente `qualitative_trace` com `attribution: model_derived`, `independence: not_claimed`, critérios, categorias, passagens, `contrary_case_status`, `contrary_passage_ids` e passos interpretativos. Cada trecho precisa existir na entrada referenciada. Casos contrários encontrados são preservados; a ausência após exame fica explícita, sem fabricar exemplo. Este contrato localiza passagens e vínculos; não decide se a categoria ou a interpretação é cientificamente adequada. Análises mistas incluem essa trilha e também a execução quantitativa pertinente.

## Revisão somente leitura

A revisão aponta para um resultado registrado e usa `reviewer_skill: validate-data` e `mode: read_only`. Registra avaliação, artefatos conferidos, recálculos, achados e limites. As avaliações possíveis são `ready_within_reviewed_scope`, `share_with_caveats` e `needs_revision`.

Todo reparo permanece com `repair_disposition: refused_in_read_only_review` e `repair_applied: false`. Isso significa que a revisão não tem autoridade de aplicação; não simula rejeição ou aprovação pessoal do pesquisador. O auxiliar confere novamente o hash do resultado e dos artefatos antes de anexar a revisão ao mesmo registro analítico.

## Limite da validação

As publicações são exclusivas e atômicas: um destino preexistente é preservado, e uma falha parcial remove somente o temporário criado pela tentativa. O retry usa um destino ainda livre; o rollback não apaga snapshot, plano, resultado ou revisão preexistente.

O módulo usa somente a biblioteca padrão. Ele não calcula estatística, executa notebooks, escolhe método, invoca conectores nem julga apoio semântico. A skill realiza o trabalho pertinente, executa as ferramentas realmente disponíveis e entrega ao módulo os artefatos observados. O JSON valida estrutura, identidade, ordem, permissões e hashes; não certifica ciência, autoria humana ou adequação metodológica.

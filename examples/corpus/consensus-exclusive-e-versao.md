# Exemplo sintético: exclusivo posterior e versão ainda não identificada

Este exemplo descreve fixtures locais. `performed_controlled` e `synthetic: true` não representam chamada real ao Consensus, decisão humana ou fonte científica.

Depois de `federation run`, `federation rank`, snowball de uma camada e `corpus init`, o contraste recebe ocorrências exclusivas com identidade explícita. Duas representações em português e inglês podem apontar ao mesmo DOI, tipo e idioma da versão; a seleção referencia ambas como evidência, mas o produtor emite uma só obra e versão. Outra ocorrência com o mesmo título e DOI diferente continua separada e, com `selection_status: candidate_only`, não entra no corpus.

O percurso público que incorpora somente o selecionado é:

```text
PYTHONPATH="<raiz-do-plugin>" python -m academic_research.federation contrast \
  --workspace <diretório> --study <study_id> --run <run_id> \
  --input <contrast.json>

PYTHONPATH="<raiz-do-plugin>" python -m academic_research.corpus additions \
  --workspace <diretório> --study <study_id> \
  --consensus-contrast <estudos/.../contrasts/<contrast_id>.json>
```

`exclusive_selection.criteria_version` deve ser a mesma do protocolo. Cada decisão registra `pertinence`, `contribution_quality`, `influence`, `roles`, `access` e `comparative_justification`. Repetir `additions` reutiliza a seleção sem duplicar versão; mudar bytes, estudo, coleta, identidade ou decisão quebra a revalidação.

Se o item selecionado chegar com `version_kind: unspecified`, `corpus ingest --version-kind published` apenas registra a observação de aquisição e mantém `version_identification`. Uma revisão ligada aos hashes atuais resolve a pendência assim:

```json
{
  "obtained_version": {
    "status": "confirmed",
    "kind": "published",
    "basis": "Folha editorial e metadados do PDF foram comparados na revisão atribuída."
  }
}
```

Quando não houver elementos suficientes, registre `status: confirmation_unavailable`, `kind: null` e o fundamento. O PDF e o Markdown continuam utilizáveis, mas o manifesto permanece `incomplete` até confirmação posterior e conserva o mesmo `version_id` no histórico.

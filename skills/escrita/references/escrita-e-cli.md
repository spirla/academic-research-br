# Contrato de unidades argumentativas

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

Execute o auxiliar a partir da raiz do plugin:

```text
python3 -m academic_research.writing writing-record \
  --workspace <diretório> --study <study_id> --writing-file <unidade.json>
```

O módulo expõe `main()` e `add_commands(subparsers)` já integrados ao wrapper do plugin.

## Entrada

O arquivo JSON representa uma unidade já redigida, editada ou traduzida pela
skill. O auxiliar persiste e confere o contrato; ele não produz prosa nem avalia
semanticamente o texto. Exemplo esquemático:

```json
{
  "schema_version": 1,
  "study_version": 1,
  "argument": {
    "argument_id": "argumento-<uuid>",
    "argument_version": 2
  },
  "unit_key": "posicoes",
  "operation": "draft",
  "supersedes": null,
  "translation_of": null,
  "section": {
    "section_id": "posicoes",
    "function": "função copiada do roteiro ativo",
    "main_claim_id": "a2",
    "supporting_claim_ids": ["a3"],
    "development": "desenvolvimento copiado do roteiro ativo",
    "transition_to": "tensao"
  },
  "adjacent_context": {
    "before": "contexto anterior ou null",
    "after": "contexto posterior ou null"
  },
  "editorial_scope": {
    "requested_operation": "draft",
    "authorized_changes": ["drafting"],
    "substantive_changes": "proposals_only",
    "roast_findings": "route_to_ticket_12"
  },
  "language": {"source": "pt-BR", "target": "pt-BR"},
  "text": "unidade argumentativa completa",
  "claim_ids": ["a2", "a3"],
  "evidence_uses": [
    {
      "use_id": "uso-1",
      "claim_id": "a2",
      "citation_id": "ref-1",
      "note_id": "fichamento-<uuid>",
      "source_id": "fonte-<uuid>",
      "source_sha256": "hash do fichamento",
      "support": "partial",
      "locator": {"start_line": 5, "end_line": 5}
    }
  ],
  "results": [],
  "bibliography": [
    {
      "citation_id": "ref-1",
      "note_id": "fichamento-<uuid>",
      "source_id": "fonte-<uuid>",
      "source_sha256": "hash do fichamento",
      "work_id": "identidade da obra",
      "title": "título registrado",
      "language": "pt"
    }
  ],
  "pending_citations": [],
  "technical_terms": [
    {
      "term_id": "termo-1",
      "source_text": "termo original",
      "source_language": "pt-BR",
      "rendered_text": "termo usado",
      "target_language": "pt-BR"
    }
  ],
  "qualifications": [
    {
      "qualification_id": "qualificacao-1",
      "claim_id": "a2",
      "text": "alcance preservado"
    }
  ],
  "substantive_proposals": [],
  "meaning_review": {
    "status": "aligned",
    "assessment": "avaliação contextual feita pela skill"
  },
  "comparison": null,
  "roast_application": {"requested": false, "finding_ids": []},
  "ai_assistance": {
    "mode": "observed_assistance",
    "model": "modelo observado",
    "session_id": null,
    "operation": "draft"
  }
}
```

`operation` aceita `draft`, `edit` ou `translate`. O escopo correspondente deve
conter, respectivamente, `drafting`, `language_edit` ou `translation` em
`authorized_changes`. Essa declaração registra o escopo usado pela skill; não
autentica quem o concedeu.

`section` deve ser cópia exata da seção ativa do roteiro. A afirmação principal
participa de `claim_ids`. Cada item de `evidence_uses` repete a identidade e o
estado de apoio que o argumento vincula à afirmação, além das linhas registradas
no fichamento. `bibliography` enumera exatamente as referências citadas. Esses
controles exigem que o mesmo `citation_id` conserve `note_id`, `source_id` e
`source_sha256`; detectam troca de arquivo ou ID, mas não demonstram que a
passagem apoia a frase redigida.

O auxiliar recusa o uso de evidência cujo fichamento aponte para fonte com acesso
`abstract` ou `excerpt`, e confere que o acesso anotado no fichamento é o mesmo dos
metadados da fonte. A necessidade de ler o texto integral vai para
`pending_citations`. Fichamento com `purpose: author_reconstruction` é aceito como
os demais; seu apoio `direct` qualifica a atribuição do passo ao autor.

## Resultados e pendências

Um resultado já disponível pode ser incluído sem executar o ticket 08:

```json
{
  "result_id": "resultado-1",
  "statement": "resultado usado pela unidade",
  "artifact": {
    "relative_path": "resultados/resultado-1.json",
    "sha256": "hash dos bytes",
    "version": "versão declarada"
  }
}
```

O caminho é relativo ao estudo, deve apontar para arquivo local regular e seu
hash é recalculado. A interpretação e a pertinência do resultado continuam sob
julgamento da skill.

Quando nenhuma referência existente for suficiente, não crie `evidence_use` nem
entrada bibliográfica. Registre:

```json
{
  "pending_id": "pendencia-1",
  "claim_id": "a2",
  "need": "material necessário",
  "reason": "por que as fontes atuais não bastam",
  "status": "pending"
}
```

Com pendências, `meaning_review.status` é `pending_evidence`. Sem pendência ou
proposta substantiva, é `aligned`.

## Edição, proposta substantiva e tradução

Uma edição informa `supersedes` igual à unidade atual no mesmo idioma. Conserva
argumento, seção, afirmações, evidências, resultados, bibliografia, pendências,
qualificações identificadas e termos técnicos. `comparison.basis_writing_id`
aponta ao predecessor e `meaning_status` é `preserved`.

Mudança de tese, método, resultado ou conclusão não entra silenciosamente no
texto. Registre-a assim:

```json
{
  "proposal_id": "proposta-1",
  "kind": "conclusion",
  "description": "mudança considerada",
  "proposed_text": "formulação separada do texto",
  "reason": "efeito sobre o argumento ou a evidência",
  "status": "awaiting_researcher_decision",
  "applied": false
}
```

Nesse caso, `meaning_review.status` e `comparison.meaning_status` usam
`substantive_change_proposed`. O auxiliar confere o estado não aplicado; a skill
decide contextualmente que a mudança é substantiva. Aplicação posterior exige a
operação de revisão do ticket 12.

Uma tradução deixa `supersedes` nulo, usa `translation_of` para a unidade atual
no idioma de origem e declara idiomas distintos. Ela conserva evidências,
resultados e bibliografia. IDs e vínculos das qualificações permanecem; seus
textos podem ser vertidos. Cada termo técnico mantém o mesmo `term_id` e usa como
origem o texto efetivamente registrado na unidade anterior. A tradução ganha
índice próprio no idioma de destino e não substitui o original.

## Seção de método da pesquisa bibliográfica

A unidade que descreve a pesquisa bibliográfica usa como resultado a coleta
registrada em `federation/runs/<run_id>/run.json` e a ordenação correspondente,
com caminho relativo e hash. O texto parte do módulo bibliográfico de
`TEMPLATE-METODOLOGIA-IA.md` e declara:

- as bases consultadas, com o Google Scholar entre elas quando consultado, e a
  forma de acesso de cada uma (interface pública no navegador, API de metadados,
  acesso institucional);
- as consultas exatas em português e em inglês;
- as datas da coleta;
- a profundidade por base, em páginas e resultados por consulta;
- o número de resultados de cada base, tirado de `source_reports`;
- as coincidências entre bases e os exclusivos de cada uma, tirados de
  `cross_source_summary`;
- as consultas interrompidas por verificação de acesso e a pendência resultante;
- os critérios de seleção, aplicados igualmente a coincidentes e exclusivos.

Cada número vem do registro, sem arredondamento nem estimativa. O texto afirma o
fato no passado ("O Google Scholar foi consultado até a segunda página de cada
consulta, em 16 de setembro de 2026"). Ele não comenta a ferramenta que coletou
os resultados nem a qualidade presumida de uma base. Base prevista e não
consultada aparece com a pendência, nunca como consultada.

## Assistência e roast

Execução observada usa `ai_assistance.mode = observed_assistance` e registra o
modelo informado pelo ambiente. Testes controlados usam `synthetic_fixture`, com
modelo e sessão nulos; isso não alega execução acadêmica independente.

`roast_application` permanece `{"requested": false, "finding_ids": []}`. Um
pedido para aplicar achados é recusado com encaminhamento ao ticket 12, onde
decisão e autorização podem ser registradas separadamente.

## Persistência

As unidades imutáveis ficam em
`estudos/<study_id>/escrita/escrita-<uuid>.json`. O índice atual por seção e
idioma fica em `escrita/registro.json`; cada estado do índice é preservado em
`escrita/versoes/<n>.json`. Edição atualiza somente o idioma editado. Tradução
cria outro ramo de idioma e mantém o original atual.

O auxiliar confere estrutura, identidade, versão, hash e estado. Ele não julga
qualidade da prosa, apoio semântico, suficiência das fontes, fidelidade da
tradução, autoria, originalidade ou adequação editorial.

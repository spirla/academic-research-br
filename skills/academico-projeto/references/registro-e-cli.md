# Contrato do registro e da CLI

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

Use o wrapper relocável do plugin:

```text
python <raiz-do-plugin>/scripts/academic-research <comando> ...
```

Não presuma que o diretório atual seja a raiz do plugin e não instale o pacote no perfil para executar o auxiliar.

## Comandos públicos

- `open --workspace <diretório> --idea <texto literal> --mode <leve|gerenciada> [--question <pergunta já formulada>]` cria o estudo. Omita `--question` se nenhuma pergunta foi feita na conversa.
- `ask --workspace <diretório> --study <id> --text <pergunta já formulada>` registra uma pergunta. Há no máximo uma pergunta aberta.
- `respond --workspace <diretório> --study <id> --text <resposta recebida>` registra a resposta literal e a liga à pergunta aberta. Não escolhe nem produz outra pergunta.
- `suspend --workspace <diretório> --study <id> --text <manifestação recebida>` registra a suspensão e conserva a pergunta aberta.
- `waive --workspace <diretório> --study <id> --text <manifestação recebida>` registra dispensa expressa sem declarar a etapa concluída.
- `resume --workspace <diretório> --study <id>` cria uma nova versão de retomada e devolve os eventos, respostas, resumo derivado, tarefas e pergunta aberta.
- `summarize --workspace <diretório> --study <id> --scope-file <json>` registra uma síntese produzida pela IA; não transforma a síntese em fala do pesquisador.

O JSON de `summarize` tem exatamente quatro listas e uma próxima tarefa:

```json
{
  "decisions": [{"text": "...", "source_event_ids": ["evt-..."]}],
  "proposals": [{"text": "...", "source_event_ids": []}],
  "rival_hypotheses": [{"text": "...", "source_event_ids": []}],
  "open_questions": [{"text": "...", "source_event_ids": []}],
  "next_task": {
    "id": "entrega-estavel",
    "delivery": "Descrição do artefato ou resultado observável.",
    "dependencies": []
  }
}
```

Uma decisão atribuída ao pesquisador exige ao menos um evento observado do pesquisador como fonte. Esse vínculo limita invenções retrospectivas, mas a marcação ainda não autentica identidade ou autoria. Propostas, rivais e pendências sem evento-fonte permanecem explicitamente derivadas do modelo.

## Artefatos

Cada estudo fica em `<workspace>/estudos/<study_id>/`:

- `registro.json`: estado canônico atual, com `schema_version`, identidade, modalidade, estado, eventos, resumo derivado e próxima tarefa;
- `versoes/NNNNNN.json`: snapshots que não são sobrescritos;
- `escopo.md`: projeção regenerada do estado canônico;
- `notas-pesquisador.md`: espaço manual que o auxiliar cria uma vez e não reescreve.

IDs de estudo são UUIDs gerados pelo auxiliar. A leitura e a escrita permanecem confinadas à pasta `estudos`; links simbólicos que desviem arquivos gerados são rejeitados. Uma colisão de versão interrompe a atualização antes de alterar o registro atual.

Eventos são o material observado ou informado ao auxiliar. O resumo é uma interpretação derivada e aponta para seu próprio evento e, quando aplicável, para os eventos usados. Extensões devem preservar os campos canônicos e incrementar `schema_version` se alterarem seu significado. Os módulos especializados registram comandos por `add_commands(subparsers)` e o wrapper central os expõe sem modificar seus contratos ou códigos de erro próprios.

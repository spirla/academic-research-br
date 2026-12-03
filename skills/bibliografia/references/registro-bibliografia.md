# Contrato de registro bibliográfico

Este contrato serve à persistência estruturada quando ela integra o trabalho. Pedido pontual pode ser entregue diretamente com fontes, decisões e limites, sem abrir estudo nem serializar todos estes campos. A modalidade `leve` da CLI também cria registro; não é pré-requisito da resposta pontual. Registros existentes conservam identidade e histórico.

O estudo deve existir em `<workspace>/estudos/<study_id>/registro.json`. Execute o módulo a partir da raiz do plugin, sem instalação global:

```text
python -m academic_research.bibliography record \
  --workspace <diretório> \
  --study <study_id> \
  --input <execução.json>
```

Para recuperar a última execução ou uma execução identificada:

```text
python -m academic_research.bibliography show --workspace <diretório> --study <study_id>
python -m academic_research.bibliography show --workspace <diretório> --study <study_id> --run <run_id>
```

O módulo também expõe `add_commands(subparsers)` usados pelo parser central já integrado. A integração usa `bibliography record` e `bibliography show`; não edite o parser central durante uma execução bibliográfica.

## Documento de entrada

O JSON contém:

- `case`, `question` e `review_design`;
- `strategies`: consultas rastreáveis;
- `language_coverage`: resultados, ausência pertinente, falha ou não execução por idioma;
- `connector`: inventário observado e execução;
- `candidates`: cada ocorrência descoberta, sem deduplicação destrutiva;
- `selection`: uma entrada por estudo, com elegibilidade, prioridade e acesso separados;
- `protocol_changes`, `reference_chaining` e `notes`.

Cada estratégia registra `query_id`, `query`, `database`, `searched_at` com fuso, `filters`, `query_language`, `publication_language_targets`, `synonyms` e `technical_vocabulary`. O conjunto deve conter consultas e alvos de publicação em `pt` e `en`.

`language_coverage.pt` e `.en` têm `status`, `query_ids` e `note`. Estados permitidos:

- `results_found` quando há candidato originalmente publicado no idioma;
- `no_pertinent_results` quando as tentativas não localizaram material pertinente;
- `search_failed` quando a tentativa falhou antes de estabelecer cobertura;
- `not_executed` quando a ferramenta necessária não foi executada.

Ausência é um resultado do percurso, não razão para inserir material impertinente.

## Conector e proveniência

`connector.availability` aceita `available`, `unavailable`, `error` ou `not_checked`. `capability_observation` registra `observed_at`, `method` e a lista `tools`; cada ferramenta contém seu nome real e os nomes de parâmetros observados no host.

`execution` registra `mode`, `tool`, `parameters` e `observed_at`. Modos:

- `real_service`: chamada concluída por ferramenta observada e conector disponível;
- `real_service_error`: tentativa por ferramenta observada que terminou em erro;
- `provided_results`: resultados entregues ao auxiliar, sem alegar chamada do conector;
- `controlled_simulation`: fixture identificado por `case` iniciado por `synthetic_`;
- `not_executed`: nenhuma chamada.

Registre ao menos um limite em `coverage_limits`. `error` só acompanha disponibilidade `error`. Uma simulação prova apenas o percurso local. Não copie nomes de ferramenta dos exemplos sintéticos para uma operação real.

Cada candidato registra:

- `candidate_id`, `study_key` e `version_key`;
- `representation` (`original_record` ou `translation`);
- `title`, `publication_language`, `publication_year` e `identifiers`;
- `consulted_material` (`metadata`, `abstract`, `snippet` ou `full_text`);
- uma ou mais `discoveries`, com `query_id`, `origin`, `retrieved_at` e `locator`;
- `citation_metric` como `null` quando desconhecida, ou objeto com `count`, `source` e `observed_at`.

`study_key` e `version_key` são atribuições da skill a partir da identidade examinada; o código não tenta inferi-las por palavras do título. Ocorrências duplicadas continuam em `candidates` com IDs e proveniências próprios. A fila contém exatamente uma seleção por `study_key`.

## Fila de leitura

Cada item de `selection` contém:

- `study_key`;
- `eligibility`: `eligible`, `excluded` ou `uncertain`;
- `exclusion_reason`: texto somente quando excluído;
- `priority`: `core`, `counterpoint`, `update`, `complementary` ou `excluded`;
- `roles`: funções acadêmicas da obra;
- `access`: `available`, `inaccessible`, `unknown`, `not_sought` ou `failed`;
- `reasons`: justificativas com `dimension` e `statement`.

As dimensões aceitas são `relevance`, `provisional_quality`, `conceptual_importance`, `currency`, `counterpoint` e `contextual_influence`. Elas tornam o julgamento explícito; o auxiliar não calcula pontuação nem examina palavras para produzi-lo.

Uma mudança de protocolo registra `change`, `reason` e `recorded_at`. `reference_chaining.status` é `performed` ou `not_performed`; realização exige o nome de uma ferramenta presente no inventário observado.

O registro válido recebe `run_id`, data técnica, snapshot imutável e um evento ligado à execução. Isso demonstra persistência estrutural, não validade científica, autoria ou qualidade da busca.

Os fixtures em `docs/evidence/ticket-04/fixtures/` são casos sintéticos. Seus títulos, métricas, ferramentas e localizadores não representam fontes ou serviços reais.

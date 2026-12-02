# Empacotamento local do plugin

## Estado da versão 3.3.0

A versão 3.3.0 oferece três distribuições isoladas: Codex, Claude Code e Antigravity. O núcleo acadêmico, as 14 skills e o auxiliar Python são comuns; cada artefato recebe apenas seu manifesto e seu adaptador em `references/harness.md`, e o alvo `claude` recebe também os agentes `agents/executor.md` (`high`) e `agents/advisor.md` (`high`, somente leitura), declarados em `targets.claude.host_files` do inventário. O manifesto do Cursor acompanha a versão do pacote.

O inventário acompanha `gates-escrita-v2.4.json`, `references/fase-final-de-prosa.md` e `references/revisao-de-ficha.md` da skill de fichamento: são 118 arquivos hasheados no destino `codex`, 117 no `claude` e 115 no `antigravity`, mais o recibo. Os hashes pertencem aos recibos de cada construção; não se declara instalação nem compatibilidade nativa de host.

## Construção isolada

Use uma raiz de saída que ainda não exista:

```sh
python3 -B scripts/build_distribution.py --output-dir /caminho/novo/distribuicoes
```

O resultado tem esta forma:

```text
distribuicoes/
├── codex/academic-research-br/
│   ├── .codex-plugin/plugin.json
│   ├── references/harness.md        # cópia de adapters/codex.md
│   └── distribution-receipt.json
├── claude/academic-research-br/
    ├── .claude-plugin/plugin.json
    ├── agents/executor.md           # só no alvo claude
    ├── agents/advisor.md            # só no alvo claude
    ├── references/harness.md        # cópia de adapters/claude.md
    └── distribution-receipt.json
└── antigravity/academic-research-br/
    ├── plugin.json
    ├── references/harness.md        # cópia de adapters/antigravity.md
    └── distribution-receipt.json
```

Também é possível construir um só destino com `--target codex`, `--target claude` ou `--target antigravity`. O diretório de saída inteiro deve continuar inexistente; o comando nunca mescla nem sobrescreve uma construção anterior.

O arquivo `docs/runtime-inventory.json` é a lista explícita da fonte. `common_runtime_files`, `skills`, `distribution_documentation` e `synthetic_examples_and_assets.files` formam o núcleo; `targets` define manifesto, adaptador e, quando houver, os arquivos próprios do host (`host_files`). O empacotador rejeita caminho absoluto ou com travessia, arquivo ausente, symlink, destino duplicado, arquivo privado ou de desenvolvimento e alvo incompatível antes de criar a saída final.

Cada pacote recebe `distribution-receipt.json` com versão, alvo, hash do inventário e SHA-256 de todos os arquivos copiados. O recibo não inclui o próprio hash, evitando autorreferência. Não há data, caminho absoluto ou outro valor variável no recibo, de modo que duas construções dos mesmos bytes sejam idênticas.

## Conteúdo e exclusões

Entram no núcleo comum:

- pacote `academic_research/`, wrapper relocável e `pyproject.toml`;
- as skills do inventário e suas referências inventariadas;
- `references/nucleo-academico.md`, `references/orquestracao.md` e `references/fase-final-de-prosa.md`;
- licença, manual, template, changelog, procedência, este documento e o inventário;
- exemplos e ativos sintéticos expressamente listados.

Não entram `tests/`, `docs/evidence/`, baseline, planos, pesquisa, caches, ambientes virtuais, corpus, manuscritos, credenciais, a fonte dos adaptadores nem o manifesto de outro host. `docs/INSTALACAO.md` pertence ao repositório-fonte porque descreve migração e estado local, não o runtime instalado.

## Verificação delimitada

A regressão do empacotador confere determinismo, filtro de manifestos, agentes só no alvo claude, igualdade do núcleo, skills do inventário, links relativos do runtime, execução do wrapper fora da raiz, recibos e falhas fechadas de segurança. A construção prova composição e identidade local dos bytes. Ela não certifica compatibilidade nativa do Codex, Claude ou Antigravity, conexão com serviços, execução de modelos, validade científica ou autoria humana.

Para uma conferência manual de relocabilidade, execute sem instalar:

```sh
python3 -B /caminho/novo/distribuicoes/codex/academic-research-br/scripts/academic-research --help
python3 -B /caminho/novo/distribuicoes/claude/academic-research-br/scripts/academic-research --help
```

Construir não instala. A atualização autorizada usa o instalador nativo de cada host, preserva a versão anterior e confere versão, caminhos e hashes; o estado observado fica no documento de instalação da fonte.

## Histórico

Os registros de execução das versões 1.0.0 a 1.0.2 saíram do repositório em dezembro de 2026 e constam só do histórico do Git. Eles não comprovam a composição atual. A licença do produto está em `LICENSE`; `docs/PROVENIENCIA.md` delimita as fontes documentais e as licenças que não se estendem automaticamente ao pacote.

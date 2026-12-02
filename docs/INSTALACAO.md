# Instalação e atualização

A fonte canônica fica em `<fonte-do-plugin>`. Gere os pacotes com o builder da fonte, executando-o a partir de um temporário externo. A distribuição 3.0.1 possui pacotes isolados em `<pacotes>/releases/3.0.1/`, para Codex, Claude Code, Antigravity e Cursor.

- Codex: a origem `~/plugins/academico-digilex` aponta para `codex/academico-digilex`; instale pelo identificador `academico-digilex@personal` no instalador nativo.
- Claude Code: o marketplace `academico-digilex-local` aponta para `claude/`, cujo catálogo seleciona `./academico-digilex`; use o instalador nativo e confira a versão retornada.
- Antigravity: use `agy plugin install` com o caminho absoluto de `antigravity/academico-digilex`; confira com `agy plugin list --json`.
- Cursor: coloque o pacote `cursor/academico-digilex` em `~/.cursor/plugins/local/academico-digilex`, mantendo seu manifesto próprio.

Confira os arquivos instalados contra o pacote e abra uma sessão nova para carregar a atualização. A instalação em um harness não atualiza os demais nem prova recarga de uma conversa já aberta.

No Windows, use os mesmos pacotes do harness correspondente, com caminhos locais da máquina. Temporários seguem a política de `references/nucleo-academico.md`: `%LOCALAPPDATA%\Temp\TrabalhoSkills`, com fallback para temporário local conferido fora do vault e do OneDrive. A instalação Windows deve ser conferida nesse próprio host.

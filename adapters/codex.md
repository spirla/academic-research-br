# Adaptador do ambiente

Use ferramentas e esquemas observados. Pesquisa nativa e conectores pertinentes vêm primeiro; navegador complementa acesso insuficiente. Configuração não comprova conexão nem execução.

Os papéis e quando acioná-los estão na [orquestração](orquestracao.md). Fixe modelo, esforço e fronteira de escrita no seletor nativo; se ele não permitir a configuração exata, use CLI autenticado de primeira parte no mesmo alcance. Não transforme subagente em tarefa lateral do usuário.

No registro formal, informe a política explícita com a manifestação já recebida antes de abrir operação nova. Defaults e perfis 1.x da CLI são compatibilidade histórica e não substituem instrução vigente. O registro local não intercepta ferramentas do host. Sessões independentes usam identificadores distintos e somente leitura.

Atualize pelo instalador, a partir da fonte. Instalação não recarrega automaticamente conversa aberta.

## Delegação

| Papel | Modelo | Como acionar |
|---|---|---|
| Redator | GPT-6 Astra medium | Conversa principal. |
| Advisor | GPT-6.2 Astra high | Papel `academico-advisor`, `sandbox_mode = "read-only"`. |
| Mecânico | GPT-6.1 Terra medium | Papel `academico-mecanico`. |
| Prosa final | GPT-6.1 Sol medium | Papel `revisor-de-prosa`, da skill `humanizer`. |

Os papéis são arquivos `.toml` em `~/.codex/agents`; os do pacote estão em `examples/codex-agents/` e o pesquisador os copia para lá. Sem o papel instalado ou sem o modelo disponível, execute na conversa principal e avise.

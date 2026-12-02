# Adaptador do ambiente

Use ferramentas e esquemas observados. Pesquisa nativa e conectores pertinentes vêm primeiro; navegador complementa acesso insuficiente. Configuração não comprova conexão nem execução.

Os papéis e quando acioná-los estão na [orquestração](orquestracao.md). Fixe modelo, esforço e fronteira de escrita no seletor nativo; se ele não permitir a configuração exata, use CLI autenticado de primeira parte no mesmo alcance. Não transforme subagente em tarefa lateral do usuário.

No registro formal, informe a política explícita com a manifestação já recebida antes de abrir operação nova. Defaults e perfis 1.x da CLI são compatibilidade histórica e não substituem instrução vigente. O registro local não intercepta ferramentas do host. Sessões independentes usam identificadores distintos e somente leitura.

Atualize pelo instalador, a partir da fonte. Instalação não recarrega automaticamente conversa aberta.

## Delegação

| Papel | Modelo | Como acionar |
|---|---|---|
| Redator | Opus 5.5 medium | Conversa principal. |
| Advisor | Opus 5.5 high (`claude-opus-5-5`) | Agente `academico-digilex:advisor`, somente leitura. |
| Mecânico | Haiku 5.5 high | Agente `academico-digilex:executor`. |
| Prosa final | Opus 5.5 low | Agente `humanizar-digilex:revisor-de-prosa`, da skill `humanizer`. |

A ferramenta de subagente aceita o modelo; o esforço vem da definição do agente. Se o modelo de um papel não estiver disponível, execute na conversa principal e avise.

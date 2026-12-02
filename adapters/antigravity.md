# Adaptador Antigravity

Use ferramentas e esquemas observados. Pesquisa nativa e conectores pertinentes vêm primeiro; navegador complementa acesso insuficiente. Configuração não comprova conexão nem execução.

Os papéis e quando acioná-los estão na [orquestração](orquestracao.md). Fixe modelo, esforço e fronteira de escrita no seletor nativo; se ele não permitir a configuração exata, use CLI autenticado de primeira parte no mesmo alcance. Não transforme subagente em tarefa lateral do usuário.

No registro formal, informe a política explícita com a manifestação já recebida antes de abrir operação nova. Defaults e perfis 1.x da CLI são compatibilidade histórica e não substituem instrução vigente. O registro local não intercepta ferramentas do host. Sessões independentes usam identificadores distintos e somente leitura.

Atualize pelo instalador, a partir da fonte. Instalação não recarrega automaticamente conversa aberta.

## Delegação

| Papel | Modelo | Como acionar |
|---|---|---|
| Redator | Gemini 4 Hydrogen (Medium) | Conversa principal. |
| Advisor | Gemini 4 Neon (Medium) | `swarm`, `action: "add"`, com o nome do modelo; somente leitura. |
| Mecânico | Gemini 4 Hydrogen (Low) | `swarm`, `action: "add"`, com o nome do modelo. |
| Prosa final | Gemini 4 Hydrogen (Low) | `swarm`, `action: "add"`, com o nome do modelo; o worker segue a skill `humanizer`. |

Leia o retorno no mural do `swarm`, confira o modelo pelo `status` e encerre o worker com `kill` ao receber a resposta. `invoke_subagent` só aceita `inherit`, `flash_lite`, `flash` e `pro`, sem esforço; use-o quando esses modelos bastarem. Sem o modelo disponível, execute na conversa principal e avise.

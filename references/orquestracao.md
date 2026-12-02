# Orquestração

Execute diretamente o que cabe na conversa. Delegação só entra por pedido ou necessidade concreta, com entrega independente, escopo de escrita e fontes acessíveis ao principal. Revisão independente pedida, inclusive roast, usa contexto distinto e somente leitura; papel simulado não a substitui.

## Política vigente

São três papéis. O redator é a conversa principal: redige e revisa. O advisor responde a dúvida técnica que o redator não resolve pelas fontes e que muda o resultado, como interpretação de fonte, validade de inferência ou coerência do argumento; lê, não grava arquivo e devolve parecer, e o redator decide e aplica. O mecânico executa volume verificável. Escolha que é do pesquisador vai a ele, não ao advisor. A ferramenta e o modelo de cada papel neste ambiente estão no [adaptador](harness.md); instrução do pesquisador no `AGENTS.md`, no `CLAUDE.md` ou no pedido prevalece sobre esse padrão. Fixe modelo e esforço em cada despacho; delegados não criam agentes nem escalam por conta própria. Snapshots e ledgers históricos conservam sua identidade e não determinam novos despachos.

No estudo registrado, `model-policy` aceita modelos e esforços explícitos com a manifestação já observada. Registre a política vigente antes de abrir operação que dependa dela; não peça ao pesquisador para repetir a escolha. No roast avulso, use `--reviewer-model`, `--reviewer-effort` e `--policy-text` para fixar a seleção autorizada sem criar estudo. Esses campos registram a escolha, não comprovam execução. Snapshots históricos conservam a configuração em que foram produzidos.

## Despacho e retomada

O pedido informa objetivo, unidade, entradas, entrega, limites e configuração. Somente o principal delega; use até dois delegados ativos, sem subdelegação, salvo instrução diferente. Confira fontes decisivas do retorno. Não acione o advisor por alteração ou entrega rotineira.

Registre configuração solicitada e execução observada, identidade e limites quando disponíveis. Recibo ambíguo pede reconciliação; antes de substituir processo, confirme encerramento. Revisão adversarial não recebe cancelamento automático por demora. Correções cobrem achados concretos; repetição sem progresso pede mudança de método ou pendência, não aprovação forçada.

O ledger `academico-intelectual-v2` é compatibilidade opcional para estudos já gerenciados por ele: seus limites, matriz histórica e pilotos continuam conferíveis e não representam a política universal da versão 2.0. Use-o somente quando seu contrato coincidir com a política autorizada. Fora disso, execute diretamente ou use despacho supervisionado do host com configuração explícita; não fabrique aprovação de perfil para satisfazer o auxiliar. Nenhum ledger intercepta universalmente ferramentas nativas.

Custo informado é o observado; cota da conta não mede esta tarefa. Envio de material privado e experimento pago precisam estar abrangidos pela autorização correspondente.

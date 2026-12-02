# Fase final de prosa

Toda skill deste plugin que entrega texto executa esta fase ao fim do próprio job. As regras gerais de prosa em português ficam na skill `humanizer`; o plugin guarda só a regra do gênero acadêmico.

## Quando roda

Depois do job da skill e das conferências próprias do gênero, antes de gerar o Word ou de entregar o texto.

## Sobre o quê

Só a prosa própria. Ficam fora a citação literal, a passagem transcrita em fichamento, a tradução fiel de trecho estrangeiro, a referência bibliográfica, a tabela e o resultado de análise.

## Como dispara

Acione a skill `humanizer` (ou `humanizer:humanizer`) no modo de etapa final de outra tarefa. Se a skill não puder ser invocada, leia o `SKILL.md` instalado dela em `~/.claude/skills/humanizer/`, `~/.codex/skills/humanizer/` ou `~/.cursor/skills/humanizer/` e siga-o. A fase integra a entrega e não pede novo comando.

Onde o ambiente delega, a fase roda em agente próprio, no modelo da linha "Prosa final" da [tabela de delegação](harness.md): o pedido leva o texto delimitado e a regra do gênero, e o agente devolve só o texto final. Sem o agente ou sem o modelo, a conversa principal faz a fase.

## Sem a humanizer

Se a `humanizer` não estiver instalada, pare e avise. Não entregue o texto como revisado.

## O que prevalece

A regra do gênero deste plugin prevalece sobre a regra geral: o registro acadêmico, a palavra precisa ainda que culta, a atribuição com passagem literal, o alcance do que a fonte sustenta e o que o plugin manda não tocar.

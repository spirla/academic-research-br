# Exemplo sintético: abertura de uma ideia ampla

Este exemplo é uma fixture de documentação. Não registra diálogo real, autoria humana verificada nem resultado científico.

Pedido em linguagem natural:

> Quero investigar como o uso de IA muda a revisão de textos acadêmicos.

A skill reconstrói essa ideia como uma proposta provisória e escolhe uma pergunta que muda o recorte, por exemplo:

> Qual problema da revisão acadêmica você quer compreender: a qualidade do argumento, a cobertura das objeções ou outra coisa?

Somente depois de a pergunta aparecer na conversa, o agente registra a abertura:

```text
python <raiz-do-plugin>/scripts/academic-research open \
  --workspace <diretório-de-registros> \
  --idea "Quero investigar como o uso de IA muda a revisão de textos acadêmicos." \
  --mode gerenciada \
  --question "Qual problema da revisão acadêmica você quer compreender: a qualidade do argumento, a cobertura das objeções ou outra coisa?"
```

Depois de uma resposta real, o agente usa `respond`. Ele só usa `ask` após formular a próxima pergunta na conversa. Se o pesquisador suspender, `suspend` conserva a pergunta aberta; `resume` devolve os eventos e essa pergunta para uma nova sessão.

O auxiliar não contém uma sequência de perguntas e não decide quando o escopo está intelectualmente suficiente. Essa condução pertence à skill, considerando as respostas disponíveis.

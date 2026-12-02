# Manual do pesquisador

Versão 2.0: o pedido define quais operações executar. Fluxos e comandos detalhados abaixo são referências para estudo gerenciado, não pré-requisitos de consulta, edição ou aquisição pontual. Leitura integral, fidelidade, decisões e fontes permanecem obrigatórias no alcance da operação. Autorizações claras de lote são traduzidas em IDs pelo agente. Política vigente de modelos: `references/orquestracao.md`; matrizes antigas são histórico. Confirme o comportamento atual na skill pertinente.

Este plugin acompanha o estudo desde uma ideia, fonte ou manuscrito existente. Você pode pedir o trabalho em linguagem natural. Estudos longos usam o percurso retomável; pedidos pontuais dispensam etapas sem relação com o problema.

A IA pode organizar, pesquisar, analisar, propor e redigir no escopo pedido, mas o pesquisador mantém as escolhas intelectuais. Pergunta, recorte, método, interpretação, contribuição e destino editorial não são decididos por registros ou modelos. O percurso fica preservado, sem certificar autoria ou originalidade.

## Passagens e diárias da ENFAM

Peça `academico-passagens-enfam` para pesquisar os voos da próxima atividade ou preencher seu formulário. O cadastro privado fica no projeto `mestrado-enfam`, e cada viagem recebe um documento datado. Datas, aeroportos, números e horários são resolvidos a cada pedido; os voos preenchidos são conferidos duas vezes e confirmados no chat. O formulário fica aberto para envio exclusivo pelo pesquisador.

## Como começar

Para abrir um artigo amplo, informe a ideia e peça uma modalidade gerenciada. Por exemplo:

> Quero abrir um artigo sobre os efeitos de ferramentas generativas na revisão por pares. Minha hipótese inicial é esta: [...]. Preserve esta formulação como minha nota inicial e faça o grilling de abertura, uma pergunta por vez. Quero delimitar problema, contribuição, alternativas, método, fontes necessárias e viabilidade antes de escrever.

O grilling reconstrói o que você efetivamente disse. A síntese da IA aparece como proposta, não como formulação retroativa sua. As perguntas tratam do que pode mudar o estudo: contribuição, hipótese rival, recorte, desenho, público, evidência ou limite. Respostas anteriores são reutilizadas. Silêncio, pausa ou dispensa não valem como concordância.

Você também pode começar de forma leve:

> Quero testar esta pergunta sem abrir um projeto completo. Faça um grilling curto e pare quando houver orientação suficiente para a próxima leitura.

Em estudo gerenciado, o repositório conserva `AGENTS.md`, escopo, notas, eventos, respostas, propostas, decisões, fontes e versões. Uma hipótese pode ser registrada como formulação do pesquisador; sugestão da IA continua identificada. Discordâncias e mudanças permanecem no histórico. O percurso torna a contribuição examinável, sem certificá-la como original.

Escolha uma única pasta como raiz do artigo. O espaço de trabalho, o corpus em PDF e Markdown, os fichamentos, a análise, a escrita, o roast, a revisão e a auditoria ficam dentro dela. A preparação do repositório usa essa própria pasta, para que a retomada não dependa de arquivos espalhados fora do artigo.

Na abertura, você recebe um escopo legível, a pergunta prioritária, alternativas, decisões já manifestadas, propostas da IA e pendências. Cabe ao pesquisador adotar um recorte, reformular a pergunta ou manter hipóteses rivais.

## Pesquisar, ampliar e ordenar a bibliografia

O plugin é geral de pesquisa científica. Área, objeto, bases, repositórios, capacidades e critérios pertencem à configuração do estudo. Em estudo em português, o Google Scholar é base padrão, somada a OpenAlex, Crossref e às bases que o pesquisador indicar, como Web of Science ou HeinOnline. A pesquisa direta/nativa do harness é prioritária; quando o acesso específico ao Scholar precisar de navegador, use subsidiariamente a capacidade observada no Codex ou Claude, com as mesmas consultas PT e EN, duas páginas por consulta salvo outra profundidade fixada no estudo, e registro de data, página, posição e "citado por". Se uma consulta encontrar CAPTCHA ou verificação anti-robô, a tentativa e a falha técnica ficam registradas e a coleta continua pelas demais fontes e ferramentas disponíveis. Os resultados são cruzados com as demais bases, com coincidências e exclusivos visíveis, e nenhum entra na seleção sem sua decisão. Cada uma aparece no plano e numa tentativa, resultado, falha ou pendência; nenhum agregador a substitui silenciosamente.

Peça pesquisa efetiva nos dois idiomas e indique o desenho e os critérios:

> Configure a busca para este estudo com as bases [...]. Pesquise de fato em português e inglês, procurando trabalhos publicados nos dois idiomas. Registre consultas exatas, sintaxe e filtros por base, data, paginação, cobertura e limites. Preserve os resultados recuperados e explique a ordenação sem nota universal.

Busca PT/EN exige estratégias reais em ambos os idiomas; traduzir o cadastro da mesma obra não cria outra publicação. Resultado ausente, falha e base inacessível são estados diferentes. Como buscas dinâmicas mudam, o percurso conserva consulta, data e snapshot sem prometer ranking futuro idêntico.

A lista separa elegibilidade, acesso e posição. A ordem recebe justificativa comparativa por **pertinência ao objeto**, **relevância científica e contribuição examinada** e **impacto acadêmico contextualizado**. Influência conceitual, metodológica, empírica ou sobre o debate pode importar. Métricas trazem fonte, data, contexto e limite de comparação; desconhecido não vira zero. Alta citação e acesso fácil não substituem pertinência ou qualidade. Trabalhos novos, contrapontos e obras cujo texto ainda não foi obtido continuam visíveis quando justificados.

O percurso integrado segue uma ordem deliberada:

1. a busca inicial nas bases configuradas reconcilia ocorrências e fundamenta a seleção; a lista dos artigos-semente é congelada antes da coleta de referências;
2. as sementes são adquiridas e ingeridas quando isso for necessário para examinar suas listas de referências;
3. o snowball percorre as referências dessas sementes em exatamente uma camada;
4. somente depois, o Consensus contrasta e complementa o conjunto, mostrando coincidências, itens exclusivos, omissões e divergências;
5. os complementos incorporados passam pelos mesmos critérios e são adquiridos e ingeridos, sem novo percurso de suas referências.

Esse percurso está implementado e foi exercitado localmente com fontes científicas sintéticas. A demonstração valida composição, identidades, hashes, estados e retomada; não equivale a pesquisa em bases reais nem comprova que um conector externo esteja disponível no ambiente do estudo.

No snowball, lista e versão das sementes são congeladas antes da coleta. Levantam-se todas as referências recuperáveis, preservando texto, localização, resolução e relação semente→referência. Repetições ajudam a perceber influência e lacunas, mas não certificam indispensabilidade. Descobertos não viram sementes automaticamente, suas referências não são percorridas e complementos não reabrem o crawl. Listas incompletas, ambiguidades e interrupções permanecem pendentes.

O Consensus contrasta e complementa; não é o único ponto de descoberta. Sobreposição entre bases não é confirmação independente, e resumo não vira evidência primária. Exclusivos são reconciliados por identidade e versão, avaliados pelos mesmos critérios e só entram no manifesto após seleção explícita. Tradução PT/EN da mesma versão não cria outro estudo, título igual não funde obras e candidato não selecionado permanece fora. A incorporação conserva a coleta e o snowball congelados, sem promover o exclusivo a semente ou abrir nova camada. O Zotero cataloga referências, arquivos e identificadores no destino autorizado. DOI, chave do item e chave bibliográfica permanecem distintos. Ambiguidades voltam ao pesquisador. Sem serviço, arquivos, exportações e BibTeX permitem continuar com o limite explícito.

## Formar o corpus local em PDF e Markdown

Toda fonte selecionada e todo complemento incorporado devem aparecer no manifesto do artigo com PDF e Markdown esperados. Quando algum deles não puder ser obtido ou convertido, a pendência continua explícita; o relatório não chama o corpus de completo.

A referência canônica aponta sempre para a publicação oficial: DOI e página da editora ou repositório responsável, quando confirmados. Origem efetiva do download e versão obtida ficam separadas: publicação, manuscrito aceito, preprint ou PDF derivado de HTML. Cópia de terceiro não se torna oficial. Sem confirmação da publicação ou equivalência entre versões, registre a dúvida sem inventar DOI, URL ou identidade. Uma versão ainda desconhecida pode ser ingerida para trabalho útil, mas mantém pendência própria e impede declarar o corpus completo. A pendência só se resolve por conferência atribuída e fundamentada; a impossibilidade justificada de confirmar continua pendência.

A ingestão liga obra, versão, PDF, hashes, ferramenta, procedimento, Markdown e diagnósticos. O MD facilita busca e fichamento, mas passagens relevantes voltam ao PDF para conferência. Paginação, referências, hierarquia, tabelas, fórmulas e figuras são preservadas ou têm a perda sinalizada. OCR não conferido e extração duvidosa de tabela ou fórmula impedem declarar fidelidade. A retomada reutiliza apenas derivados dos mesmos bytes e perfil; versões divergentes permanecem separadas.

Um PDF já ingerido não é trocado silenciosamente. Se o arquivo preservado estava errado ou incompleto — por exemplo, a página foi impressa com as respostas de um FAQ recolhidas —, obtenha o documento correto num novo lote de aquisição e peça a substituição expressa, com o motivo:

> O PDF desta obra saiu incompleto: a página foi impressa com as respostas recolhidas. Adquiri o arquivo completo em outro lote. Substitua o PDF ingerido, registre esse motivo e reabra a conferência.

Sem esse pedido, a ingestão continua recusando bytes divergentes para a mesma obra e versão. Na substituição, nada é apagado: o PDF anterior permanece no lugar, com o Markdown, o cadastro como fonte e as conferências que dele derivaram, e o manifesto registra o motivo, a data, o lote de origem e os hashes antigo e novo. O novo PDF recebe outro nome e Markdown e cadastro próprios. A conferência técnica volta a ficar pendente, porque a revisão anterior se ligava aos bytes substituídos. Fichamentos já feitos continuam apontando para o texto de que partiram; conferi-los contra a nova fonte é decisão do pesquisador.

## Ler fontes e construir o argumento

O fichamento reconstrói o texto do autor pelas palavras dele. A IA seleciona os trechos que carregam o raciocínio do autor, na ordem do texto, até que quem leia só os trechos reconstrua o trabalho inteiro: problema, tese, conceitos, passos do argumento, método, achados, objeções e ressalvas do próprio autor e conclusões. Cada trecho é literal, pode atravessar páginas quando a ideia e suas ressalvas exigirem, leva a chamada ABNT com a página impressa e recebe um comentário curto que diz o passo do raciocínio, sem avaliar o autor e sem ligá-lo ao artigo em elaboração. A seleção segue o autor, nunca a tese do artigo. Quando o autor pondera logo depois, a ponderação entra junto. Em texto de língua estrangeira, cada trecho fica no original e ganha, logo abaixo, a tradução mais fiel possível ao sentido e aos termos técnicos, literal quando possível; termo sem equivalente consolidado mantém o original entre parênteses. No Word, a tradução aparece sob a citação, com o mesmo recuo, em itálico; o grifo no Zotero continua só sobre o original. Quando o artigo cita a tradução, a chamada leva `tradução nossa`.

Com os trechos escolhidos, a IA relê o texto inteiro em uma passada e acrescenta o que faltou, registrando no próprio arquivo o que foi acrescentado e por quê. O arquivo fecha com síntese que amarra os trechos; três parágrafos são sugestão, não bloqueio quantitativo. Gates conferem a transcrição contra a fonte, a página, a ordem, a cobertura de cada parte do texto, a leitura integral, a prosa e a clareza da síntese. O resultado sai em Markdown; Word ABNT integra a entrega quando solicitado e o registro dos trechos é necessário quando a ficha alimentar o estudo. No Zotero, cada trecho pode virar um grifo com o comentário anexado.

Para uma obra:

> Fiche este capítulo pela reconstrução do texto da autora. Use só o texto integral, faça a leitura integral de conferência, gere o Word e registre os trechos no estudo.

Para a base inteira:

> Fiche toda a base selecionada do estudo, obra por obra. Liste as obras que só têm resumo e deixe-as pendentes.

Resumo e excerto não são fichados. Uma fonte registrada só com resumo aparece como pendência até que o texto integral seja obtido, convertido e registrado. Na escrita, fichamento de resumo ou excerto é recusado como apoio.

O fichamento feito para examinar uma afirmação específica continua disponível. Ele liga a passagem a uma afirmação e classifica o apoio como direto, parcial, contextual, contrário ou não conferido. No fichamento de reconstrução, o apoio direto só atribui o passo ao autor; a afirmação do artigo que for além do autor pede exame próprio sobre a mesma passagem. Metadados, DOI, hash e localização ajudam a rastrear a leitura; nenhum deles prova que a passagem sustenta semanticamente uma afirmação.

Depois, peça o mapa do argumento:

> Compare os fichamentos e proponha um mapa argumentativo. Mostre a função de cada seção, as fontes de cada afirmação, a melhor objeção, o que mudaria a conclusão e os limites da contribuição.

O resultado sintetiza a conversa entre as fontes. A originalidade é descrita contra a literatura efetivamente examinada e permanece `não certificada`. A contribuição ganha força pelo percurso: escolhas do pesquisador, confronto com alternativas, fontes localizadas e limites explícitos. Ausência de resultado numa busca não prova novidade.

## Analisar somente quando for pertinente

Análise entra quando a pergunta e o desenho exigirem. Um ensaio teórico pode dispensá-la com justificativa. Em estudo quantitativo, informe pergunta, unidade de análise, dados, dicionário, exclusões, método, parâmetros, fase exploratória ou confirmatória e saídas desejadas. Em estudo qualitativo, indique corpus, critérios interpretativos, categorias e como tratar casos contrários.

Peça, por exemplo:

> Examine estes dados segundo o plano registrado. Use apenas os especialistas de Data Analytics pertinentes. Preserve as entradas, registre transformações, resultados, incerteza, interpretação e limites em partes separadas. A revisão dos cálculos deve ser somente leitura.

O plugin escolhe o menor apoio adequado: qualidade dos dados, notebook, visualização ou validação. Não cria gráfico ou estatística por rotina. Resultados quantitativos apontam para dados, código, parâmetros e ambiente usados. A análise qualitativa conserva passagens, critérios, percurso interpretativo e casos contrários. Uma interpretação do modelo recebe essa atribuição e não é independente.

## Escrever com controle autoral

A escrita trabalha por unidades argumentativas completas: um bloco com função, afirmação, apoio, desenvolvimento e ligação com o contexto. Um bom pedido inclui o trecho anterior e o seguinte:

> Redija a seção que explica a tensão entre estas duas posições. Use somente os fichamentos indicados, preserve os qualificadores e deixe citações pendentes visíveis. Se a melhoria exigir mudar tese, método, resultado ou conclusão, apresente a mudança como proposta não aplicada.

Resumo não sustenta citação. Ele ajuda a triar fontes e a entender o contexto, mas toda afirmação atribuída a um autor vem de passagem literal do texto integral, com página ou outro localizador, e a paráfrase tem atribuição e localizador na prosa e passagem literal conferida no dossiê, sem obrigação de transcrevê-la também no manuscrito. Fonte ainda sem texto integral lido fica em `pending_citations`. Quem escreve com o Zotero à mão pode conferir ali o texto integral e a página de cada passagem antes de pedir a redação; o plugin não depende dessa integração.

A IA pode ajustar linguagem no escopo autorizado sem pedir decisão frase a frase. Ela não pode acrescentar causalidade, generalização, certeza, mecanismo ou novidade ausente do argumento e das evidências. Tradução permanece ligada ao original e não conta como novo estudo.

Os gates de escrita usam a fonte canônica 2.4.0. Ela conserva as regras derivadas dos guias refinados do vault, as quatro construções proibidas adaptadas da skill de prosa jurídica (metadiscurso, inclusive roteiro de seções, narração do percurso da pesquisa fora da seção de método, vocabulário das instruções e ferramentas, e jargão de engenharia por decalque) e acrescenta alertas de leitura para conector empolado, moldura de marketing, substantivo decorativo, período com mais de 40 palavras, enumeração ambígua, cadeias de gerúndio ou de relativos e cacoete. Os gates distinguem veto expresso, construção proibida, alerta contextual, proteção semântica e escolha humana. A construção proibida aparece como candidata e bloqueia a entrega quando a leitura a confirma. Na conferência final, candidata sem avaliação também trava a entrega, com o estado `assessment_required`. A régua de leitura está em `skills/academico-escrita/references/prosa-academica.md` e guarda a regra do gênero acadêmico. As regras gerais de prosa ficam na skill `humanizer`, instalada à parte: toda skill que entrega texto a aciona ao fim do trabalho, pela fase final de prosa descrita em `references/fase-final-de-prosa.md`, e para com aviso quando ela não está instalada. O artigo argumenta a favor da própria tese, e cada conclusão tem o alcance das fontes, dito pela precisão da afirmação e da atribuição. Citações, títulos de fontes e termos técnicos são contextos protegidos, e um alerta não autoriza adulterá-los. Em inglês, a lista portuguesa não é aplicada por tradução mecânica; a revisão precisa julgar o idioma e registrar lacunas. O gate localiza e relata, mas não edita nem detecta autoria.

## Formatar e conferir o .docx no padrão ENFAM

Com a versão ativa aplicada pela revisão, peça a formatação indicando o trabalho:

> Formate a versão ativa do artigo em .docx no perfil enfam-rejub e faça a conferência final, por script e por leitura.

A skill segue um único padrão, o da ENFAM. `enfam-rejub` aplica o item 2.3 do Edital ENFAM 14/2026 e serve também ao artigo das disciplinas do mestrado; `enfam-coletanea` aplica o item 2.3 do Edital ENFAM 13/2026; `enfam-dissertacao` aplica as Diretrizes ENFAM de dissertação v1.7, com os estilos do modelo .docx da ENFAM. Quando o documento ENFAM remete a uma NBR, como a NBR 6023:2025 nas referências ou a NBR 10520:2023 nas citações, a regra cita a NBR e o item remetidos. Regra que a ENFAM não traz nem remete fica fora. Nos três perfis, a entrelinha é 1,5 em todo o texto, inclusive resumo e abstract; citação longa, notas e referências saem em espaço simples.

`abnt-build` gera o .docx em destino novo e confirma que o texto coincide com o Markdown. `abnt-check` grava um relatório JSON com cada achado localizado, o documento ENFAM, o item, a NBR remetida e a severidade: `erro` para exigência expressa, `alerta` para recomendação ou forma tirada de exemplo. Achado incerto, como contagem de páginas ou palavra-chave com maiúscula, vem marcado como indício e sai como alerta até a leitura confirmar. `abnt-extract` numera os parágrafos para a leitura manual, que confirma ou descarta cada alerta e cada indício. Corrigir chamada, referência ou ordem da lista altera o manuscrito e passa pela revisão, com decisão, ordem e aplicação; o .docx é gerado de novo a cada versão.

## Discutir ideias, fontes e interpretações

Grilling e debate podem ocorrer em qualquer etapa. Sem fontes, testam coerência, pressupostos e alternativas, sem confirmar fatos, adequação empírica ou novidade. Com fonte ou corpus delimitado, posições e objeções apontam para passagens. Em pesquisa aberta, o estado da busca permanece explícito.

Peça, por exemplo:

> Debata minha interpretação contra estes três fichamentos. Reconstrua primeiro a posição mais forte de cada lado, conserve dissensos e retire objeções vencidas pelo contexto.

Os registros guardam apenas eventos ocorridos: perguntas, respostas, posições, objeções, melhores respostas, dissensos e mudanças de entendimento. Uma síntese derivada não vira transcrição. Papéis representados dentro da mesma conversa são `papéis simulados`; somente sessões separadas, com contexto independente e recibo observável, podem ser apresentadas como independentes.

O modelo do host conduz o trabalho em esforço alto — Opus 5.5 no Claude Code, GPT-6 Astra no Codex — e o mesmo modelo, em sessão independente e somente leitura, revisa, inclusive no roast acadêmico. Trabalho mecânico delegado roda em esforço baixo e só em classe aprovada ou piloto autorizado. Indisponibilidade de um transporte permanece indisponibilidade; não é preenchida por um papel fictício ou por troca silenciosa de modelo.

## Fazer o roast e decidir o que muda

Quando houver uma versão fixada do manuscrito, peça:

> Faça um roast acadêmico leal desta versão e dos materiais indicados. Reconstrua a melhor defesa antes de criticar, use apenas lentes pertinentes ao desenho, localize cada achado e não altere nenhum arquivo.

O roast é independente e somente leitura, no modelo do host em esforço alto ou na política que o estudo fixou. Ele examina alinhamento entre pergunta e conclusão, método e inferência, fontes e contrapontos, contribuição, estrutura, clareza e atribuição; dados, ética ou regras editoriais entram quando pertinentes. Não há quota de defeitos. Uma objeção vencida pelo contexto é retirada ou reclassificada.

O parecer produz achados para leitura. Três atos continuam separados:

1. **Decisão:** aceitar, rejeitar, adiar, pedir alternativas, pedir aprofundamento ou decidir não mudar um achado.
2. **Autorização:** identificar o lote e a versão abrangidos pela ordem. Uma manifestação clara como “aplique as correções propostas” basta para o lote identificável; a ferramenta associa os IDs sem exigir nova mensagem.
3. **Aplicação:** criar uma nova versão apenas com os itens autorizados e mostrar a comparação.

Assim, “concordo com o achado 2” não significa “edite o manuscrito”. Um pedido válido seria: “Aceito os achados 2 e 4. Prepare alternativas para ambos, mas ainda não aplique”; depois: “Aplique apenas a alternativa B do achado 2 à versão atual”.

## Auditar, retomar e entrar por outros pontos

A auditoria examina a versão destinada à entrega, seus materiais associados e os formatos inspecionáveis. Ela separa conclusão técnica de pendência científica ou editorial. Mudança de tese, método, evidência central ou conclusão reabre somente as lentes e entregas dependentes; o parecer anterior permanece histórico. Requisito editorial sem fonte e data conferidas permanece pendente.

Para retomar, peça: “Retome este artigo a partir dos registros e mostre escopo ativo, decisões, propostas abertas, versão atual, pendências e próxima entrega”. Ao encerrar uma rodada, preserve também as retomadas da revisão e da auditoria final. Assim, outra sessão reencontra a crítica aceita, as propostas sem autorização, as alterações aplicadas, a versão entregue e as reaberturas ainda necessárias. A retomada usa os registros, sem reconstruir respostas pela memória da conversa.

O repositório do artigo tem dois arquivos para a passagem de trabalho entre sessões e agentes. `ESTADO.md` descreve o presente: fase atual, o que está feito e em andamento, pendências e bloqueios com responsável, próximo passo concreto, decisões vigentes com remissão ao registro, mapa dos arquivos principais e regras suas que valem para o estudo. É atualizado em marcos relevantes ou na passagem de trabalho, quando houver mudança de estado. `CHANGELOG.md` só recebe acréscimos: uma entrada datada por sessão ou marco, com fases concluídas, decisões de escopo e seleção que você tomou, artefatos produzidos e mudanças de plano, sem minúcias de redação. A sessão seguinte começa lendo `ESTADO.md`. Os dois são manuais-assistidos: o plugin cria o modelo mínimo na preparação e nunca os regenera. `ESTUDO.md` e `retomada.md` são diferentes: projeções geradas do registro canônico, que não se editam à mão. Para fechar uma sessão, peça: “Atualize o ESTADO.md e acrescente a entrada de hoje ao CHANGELOG.md”.

Também é possível entrar diretamente por uma fonte (“fichar e relacionar ao estudo”) ou por um manuscrito (“fazer roast desta versão”), e pular análise quando ela não se aplica. O percurso serve ao trabalho; não transforma cada etapa em ritual.

## O que está disponível e o que depende do ambiente

Há três níveis que não devem ser confundidos:

- **Capacidade implementada:** as onze skills e o auxiliar local preservam identidades, fontes, versões, decisões e estados. A busca multibase configurável, o ranking justificado, o snowball de uma camada e o corpus PDF/MD integram o mesmo percurso. Os comandos especializados continuam utilizáveis isoladamente.
- **Validação local:** testes e um miniestudo sintético verificaram estrutura, hashes, permissões, retomada e a ligação entre seleção, corpus, fichamento, argumento, análise, escrita, revisão e auditoria. Isso não certifica método, apoio semântico, autoria, originalidade ou qualidade científica.
- **Serviço externo pendente:** a execução real de bases, repositórios, Consensus, Zotero e especialistas depende das capacidades observadas e das autorizações do estudo. Documentação ou instalação não prova conexão. Nenhuma operação remota com esses serviços foi observada na demonstração integrada.

O plugin próprio não exige reinstalar pacotes acadêmicos antigos. Zotero, Consensus e Data Analytics permanecem apoios preservados. Consulte a [procedência](docs/PROVENIENCIA.md), o [guia de empacotamento](docs/EMPACOTAMENTO.md) e as [onze skills](skills/). Planos e especificações internas permanecem registros de desenvolvimento, fora do pacote distribuível.

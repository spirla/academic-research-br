# Especificação — Pesquisa e escrita acadêmica com autoria humana

**Status:** ready-for-agent  
**Tipo:** especificação de produto para decomposição em tickets  
**Versão:** 1.4 — 12/09/2026  
**Elaboração:** chat principal, conforme solicitação de planejamento pelo Astra  
**Estado da arquitetura:** proposta consolidada do principal: dez skills próprias, com responsabilidades e contratos abaixo. A seleção de mecanismos do corpus continua sem preferência por pacote; não há decisão de criar um fork.

Esta é a síntese canônica da conversa. Substitui as propostas anteriores. O estado ready-for-agent permite decompor os contratos em tickets; não declara que o plugin esteja implementado. A prioridade expressa do pesquisador é uma técnica rigorosa e eficiente de escrita acadêmica com IA. As dez skills são a proposta de organização do principal, distinguida dos requisitos expressamente definidos pelo pesquisador.

## Base e limite desta especificação

A base da técnica e do plano é exclusivamente o corpus de skills e plugins já adquirido e examinado no laboratório. Não iniciar pesquisa adicional na internet, levantamento de outros pacotes ou nova revisão bibliográfica para definir o método. A consulta anterior sobre a data do repositório Wenyu respondeu a uma pergunta específica e não estabelece preferência de adoção. As buscas externas posteriores não integram a fundamentação desta especificação.

O trabalho imediato é sintetizar as técnicas do corpus e estabelecer o plano do plugin. Cenários de teste verificam a implementação; não se tornam uma nova pesquisa extensa que bloqueia o planejamento. Uma comparação futura de uso permanece proposta, sem condicionar a entrega documental atual.

## Problema

O pesquisador quer usar IA para desenvolver pesquisa e escrita acadêmica com rigor, originalidade e participação intelectual examinável. Dispõe de ferramentas bibliográficas e encontrou numerosos pacotes de skills, versões e procedimentos sobrepostos. Precisa de um fluxo coerente que ajude a pensar, pesquisar, escrever e revisar, sem transformar o estudo em produção automática de texto ou em manutenção excessiva de registros.

A contribuição humana deve permanecer na formulação da pergunta, no recorte, no método, na interpretação e nas decisões. O pesquisador também precisa de interlocução exigente: perguntas difíceis, confronto de fontes e ideias e um roast acadêmico leal. O parecer deve ser entregue para sua leitura; a IA não pode aplicar suas próprias recomendações automaticamente.

A revisão documental realizada oferece contexto suficiente para especificar esse produto, embora sua validação de cobertura ainda tenha pendências. Ela não demonstra que alguma combinação de ferramentas escreve melhor nem que os pacotes examinados funcionam como anunciado.

## Solução

Um plugin modular que acompanhe o percurso do pesquisador, de uma ideia ou fonte até um manuscrito revisado. O uso começa por um pedido simples em linguagem natural. Registros mais completos aparecem quando o tamanho do estudo, as revisões ou as dependências os justificarem.

O percurso principal é: apresentar a ideia → grilling de abertura → delimitar pergunta, contribuição, método e recorte → pesquisar em português e inglês → obter, organizar e examinar fontes → construir argumento e executar análises pertinentes → produzir rascunho → roast acadêmico final → decisões do pesquisador → aplicação das mudanças expressamente autorizadas → conferência da versão entregue.

O grilling integra a abertura de um artigo, sem depender de um comando adicional. Pode ser retomado quando nova evidência mudar o problema. Discussões pontuais ou retomadas de estudos existentes aproveitam o escopo já registrado. A revisão adversarial científica integra o encerramento do artigo; a conferência técnica posterior à aplicação de mudanças não a substitui. A dispensa expressa de uma etapa é registrada como dispensa, nunca como execução concluída.

Especificação, tickets e execução organizam entregas delimitadas desse percurso. A conclusão de um ticket significa entrega examinada dentro do seu escopo; o resultado pode refutar a hipótese, revelar insuficiência de evidência ou exigir revisão de decisões anteriores.

A revisão aberta dos pacotes informa uma comparação de mecanismos: formas de leitura, estruturação do argumento, redação, verificação e crítica. Nenhum repositório, inclusive WenyuChiou, recebe preferência prévia. A técnica é definida por sua contribuição para qualidade científica, clareza, originalidade examinável e controle humano; depois se avalia se convém adotar, combinar, adaptar ou construir os mecanismos necessários. Fork, composição e implementação própria continuam alternativas.

## Histórias de usuário

1. Como pesquisador, quero começar por uma ideia, pergunta, fonte ou rascunho, para avançar a partir do material que já possuo.
2. Como pesquisador, quero uma modalidade leve para uma discussão ou edição pontual, para não ter de abrir um projeto completo a cada pedido.
3. Como pesquisador, quero uma modalidade gerenciada para estudos maiores, para conservar versões, decisões e dependências.
4. Como pesquisador, quero delimitar pergunta, finalidade, público, recorte e contribuição pretendida, para tornar o estudo intelectualmente claro.
5. Como pesquisador, quero receber propostas de método com seus pressupostos e limites, para escolher um desenho adequado à pergunta.
6. Como pesquisador, quero distinguir pesquisa exploratória, revisão narrativa, revisão sistemática e outros desenhos, para que o relato corresponda ao trabalho efetivamente realizado.
7. Como pesquisador, quero registrar uma formulação própria antes de sugestões substantivas da IA quando isso me ajudar, para examinar como minha ideia se desenvolveu.
8. Como pesquisador, quero poder dispensar essa etapa inicial ou registrar influência anterior da IA, para que o histórico seja fiel e o procedimento não vire um ritual.
9. Como pesquisador, quero confrontar minha hipótese com rivais e contraexemplos, para aprofundar a contribuição em vez de apenas confirmá-la.
10. Como pesquisador, quero organizar buscas com consulta, data, filtros, base e limitações, para compreender sua cobertura e reproduzi-las quando possível.
11. Como pesquisador, quero usar Consensus quando disponível, para descobrir trabalhos candidatos com proveniência preservada.
12. Como pesquisador, quero distinguir metadados, resumos, trechos e leitura integral, para não atribuir ao estudo uma leitura que não aconteceu.
13. Como pesquisador, quero registrar exclusões, duplicatas e mudanças de protocolo quando o desenho exigir, para explicar como o corpus foi constituído.
14. Como pesquisador, quero usar Zotero para identificar e organizar referências, para manter vínculo entre biblioteca, fonte e manuscrito.
15. Como pesquisador, quero distinguir DOI, chave do item Zotero e chave bibliográfica, para evitar correspondências erradas.
16. Como pesquisador, quero que resultados bibliográficos ambíguos sejam apresentados como tal, para impedir a seleção silenciosa do primeiro resultado.
17. Como pesquisador, quero continuar com arquivos fornecidos ou exportados quando um conector estiver indisponível, para não perder o trabalho já realizado.
18. Como pesquisador, quero fichamentos que separem passagem, posição da fonte, interpretação e hipótese, para retornar à evidência e avaliar a leitura.
19. Como pesquisador, quero relacionar afirmações a passagens localizadas e ao grau de apoio, para distinguir apoio direto, parcial, contextual, contrário ou ainda não conferido.
20. Como pesquisador, quero avaliar pertinência, método, limitações e evidência contrária de uma fonte, para não confundir prestígio, citações ou existência de DOI com qualidade.
21. Como pesquisador, quero construir um mapa de argumentos e objeções, para perceber dependências, lacunas e alternativas de interpretação.
22. Como pesquisador, quero comparar a contribuição proposta com a literatura efetivamente examinada, para defender originalidade com limites explícitos.
23. Como pesquisador, quero produzir estrutura e rascunhos compatíveis com meu argumento e meu método, para desenvolver o texto sem fortalecer indevidamente as conclusões.
24. Como pesquisador, quero ajuda de redação, tradução e edição em escopo autorizado, para melhorar a comunicação mantendo visíveis as mudanças substantivas.
25. Como pesquisador, quero preservar termos técnicos, decisões consolidadas e minha intenção, para que preferências estilísticas da IA não alterem o estudo.
26. Como pesquisador, quero grilling com perguntas priorizadas e graduais, para testar minhas premissas e aprofundar compreensão sem sobrecarga.
27. Como pesquisador, quero debater uma fonte, interpretações de várias fontes ou ideias sem fontes, para explorar divergências conforme o material disponível.
28. Como pesquisador, quero distinguir simulação de papéis e avaliação por sessões independentes, para entender a natureza real do confronto.
29. Como pesquisador, quero registrar perguntas, respostas, objeções e mudanças de entendimento, para retomar discussões sem transformar resumos em transcrições literais.
30. Como pesquisador, quero encerrar ou suspender uma discussão preservando dúvidas e dissensos, para evitar rodadas sem ganho ou consenso artificial.
31. Como pesquisador, quero receber um roast acadêmico incisivo e leal, para identificar as objeções mais fortes que sobrevivem ao exame do contexto.
32. Como pesquisador, quero que a crítica considere a melhor resposta disponível e possa retirar uma objeção, para não receber defeitos inventados para preencher uma quota.
33. Como pesquisador, quero lentes pertinentes ao tipo de estudo, para diferenciar validade, relato, divergência interpretativa, exigência editorial e preferência de estilo.
34. Como pesquisador, quero ler o parecer antes de qualquer alteração, para manter controle sobre o destino do manuscrito.
35. Como pesquisador, quero aceitar, rejeitar, adiar, pedir alternativas ou aprofundamento por achado, para expressar decisões específicas sem aprovar o parecer inteiro.
36. Como pesquisador, quero que concordância com uma crítica seja distinta da autorização de aplicá-la, para que uma conversa intelectual não se converta em edição automática.
37. Como pesquisador, quero aplicar somente mudanças expressamente autorizadas e receber uma comparação entre versões, para verificar o alcance real da alteração.
38. Como pesquisador, quero que mudanças no rascunho ou nas evidências invalidem verificações dependentes, para não usar aprovação de uma versão antiga como se fosse atual.
39. Como pesquisador, quero auditoria final da versão resultante e de seus arquivos associados, para conferir consistência, referências, limites e pendências.
40. Como pesquisador, quero conhecer as políticas atuais do destino editorial e os usos de IA efetivamente realizados, para decidir a declaração pertinente sem inventar conformidade.
41. Como pesquisador, quero saber quais materiais serão processados por cada serviço, para controlar o uso de conteúdo inédito, restrito ou pessoal.
42. Como pesquisador, quero que instruções inseridas em fontes sejam tratadas como conteúdo, para que não alterem minhas permissões, arquivos ou destinos.
43. Como pesquisador, quero transformar a especificação em tickets com dependências e critérios de aceite, para executar etapas completas e verificáveis.
44. Como pesquisador, quero reabrir entregas afetadas por nova evidência preservando o resultado anterior, para revisar o estudo sem apagar seu percurso.
45. Como pesquisador, quero documentação e exemplos que usem a designação pesquisador, para que o pacote não dependa de minha identidade pessoal.
46. Como pesquisador, quero comparar o núcleo aproveitado e as extensões próprias, para entender a origem de cada mecanismo e manter futuras atualizações controláveis.

47. Como pesquisador, quero buscas e artigos em português e inglês como padrão, para conservar a literatura pertinente nos dois idiomas.
48. Como pesquisador, quero priorizar trabalhos por relevância, qualidade, importância e influência contextualizada, para não selecionar apenas os mais citados ou fáceis de baixar.
49. Como pesquisador, quero aquisição automática em lote nas rotas de acesso autorizadas, para obter e organizar materiais sem intervenção por arquivo.
50. Como pesquisador, quero uma fila explícita de textos centrais ainda inacessíveis, para não confundir dificuldade de acesso com baixa importância.
51. Como pesquisador, quero que o coordenador use os plugins disponíveis de qualidade, análise e visualização de dados, para aproveitar especialistas preservando o plano científico.
52. Como pesquisador, quero rastrear cada resultado analítico até seus dados, código e versão, para sustentar as afirmações do manuscrito.
53. Como pesquisador, quero que a abertura de um artigo inclua grilling sobre a ideia, para esclarecer o problema e decidir um escopo viável antes da redação extensa.
54. Como pesquisador, quero examinar relevância, contribuição pretendida, explicações rivais, método, fontes necessárias e limites, para transformar a ideia em um projeto defensável sem receber uma tese pronta imposta pela IA.
55. Como pesquisador, quero que o grilling reutilize minhas respostas e priorize uma pergunta por vez, para aprofundar escolhas importantes sem repetir um questionário inteiro.
56. Como pesquisador, quero um resumo de escopo que separe minhas decisões, sugestões e pendências, para orientar a pesquisa sem transformar silêncio em aprovação.
57. Como pesquisador, quero uma revisão adversarial científica ao final do artigo, para enfrentar objeções relevantes antes de decidir a versão a entregar.
58. Como pesquisador, quero que o roast examine a melhor defesa do texto e distinga falhas demonstradas de divergências e dúvidas, para receber crítica leal e proporcional.
59. Como pesquisador, quero que o plugin próprio reúna os métodos acadêmicos, para substituir os pacotes acadêmicos anteriormente instalados sem perder as funções necessárias.
60. Como pesquisador, quero manter Zotero, Consensus e Data Analytics como ferramentas de apoio, para que a substituição dos métodos não duplique bibliotecas, buscas e execução analítica.
61. Como pesquisador, quero que alterações substantivas após o roast reabram as lentes afetadas, para que a avaliação corresponda à versão realmente entregue.

## Decisões de implementação

### Requisitos definidos na conversa

- **Autoria:** a IA propõe, organiza, pesquisa e redige no escopo solicitado; escolhas intelectuais e aprovação editorial pertencem ao pesquisador. Nenhum registro certifica autoria, compreensão ou originalidade.
- **Discussão:** grilling, debate e roast são operações distintas, mesmo que compartilhem implementação e registro. Não exigir fonte para ideação, mas não confirmar fatos ou novidade sem evidência.
- **Abertura:** iniciar o artigo com grilling de escopo, reaproveitando contexto existente. O resultado identifica pergunta, contribuição pretendida, recorte, desenho, público, viabilidade, alternativas e decisões ainda abertas.
- **Encerramento:** produzir roast acadêmico final para leitura do pesquisador. A aplicação autorizada e a auditoria da versão resultante são operações posteriores; nenhum parecer aplica a si próprio.
- **Controle editorial:** o parecer não altera o manuscrito. Aceitar uma crítica não autoriza sua aplicação. A ordem de aplicar identifica os achados e o alcance autorizado.
- **Registro:** conservar fontes, passagens, afirmações, decisões, versões e eventos relevantes. Mensagens humanas, propostas de IA e sínteses derivadas são distinguíveis. Não inventar mensagens, IDs de sessão, dados ou manifestações humanas.
- **Execução:** adotar o percurso to-spec, to-tickets e implement, com entregas completas, dependências reais e provas proporcionais. Não usar o estado de tarefa como declaração de verdade científica.
- **Idiomas:** toda pesquisa bibliográfica usa estratégias em português e inglês e busca artigos nos dois idiomas, sem quota artificial. Registrar língua da publicação e traduções vinculadas ao original.
- **Documentação:** usar pesquisador nos textos próprios e exemplos. Preservar citações, licenças e identificadores de terceiros quando necessários à proveniência, sem reutilizá-los como personalização do produto.
- **Modelos do projeto:** o plano final fica no principal solicitado pelo pesquisador. Sol medium pode fornecer insumos, em modo somente leitura, sem ultrapassar o limite de cinco agentes incluindo o coordenador nem os limites menores do ambiente.
- **Substituição:** concentrar os métodos acadêmicos no plugin próprio. Zotero, Consensus e Data Analytics são preservados como apoios; o funcionamento não exige reinstalar os pacotes acadêmicos removidos.

### Dez skills propostas

Os nomes abaixo constituem a proposta consolidada de interface. A separação considera a finalidade do pedido, o contexto necessário e a autoridade para alterar artefatos. Bibliotecas, versões, evidências e discussões são compartilhadas; cada skill não cria seu próprio cadastro concorrente.

| Skill | Entrada e responsabilidade | Entrega principal | Limite |
|---|---|---|---|
| **academico-projeto** | Ideia, objetivo ou estudo existente; chamar o grilling de abertura, consolidar pergunta, recorte e desenho e coordenar especificação, tickets e retomadas | Escopo do artigo, protocolo proporcional ao desenho e tarefas com dependências | Não inventar decisões do pesquisador nem exigir projeto completo para uma consulta pontual |
| **academico-bibliografia** | Pergunta e critérios; buscar em PT/EN, priorizar, deduplicar, obter textos e organizar referências no Zotero | Corpus rastreável, estratégias de busca, prioridades e pendências de acesso | Citações e acesso não substituem qualidade; resultado de busca não equivale a leitura |
| **academico-fichamento** | Fonte ou conjunto delimitado de fontes; leitura localizada e crítica, com distinção entre passagem, posição da fonte e interpretação | Fichamentos e evidências ligadas às versões lidas | Não afirmar leitura integral nem suporte semântico sem exame suficiente |
| **academico-argumento** | Escopo, fichamentos, ideias e objeções; sintetizar a conversa acadêmica, testar a contribuição e estruturar o raciocínio | Mapa argumentativo e roteiro de escrita, com limites e contrapontos | Não converter lacuna da busca em prova de originalidade nem impor IMRAD a todo estudo |
| **academico-analise** | Pergunta, desenho, dados e plano; coordenar análise qualitativa, quantitativa ou mista conforme necessidade e especialistas disponíveis | Resultados reproduzíveis ou procedimento interpretativo rastreável, código quando pertinente e limitações | Não decidir método pelo software disponível, explorar resultados como se fossem confirmatórios nem alterar dados silenciosamente |
| **academico-escrita** | Roteiro, evidências, resultados e escopo editorial; redigir, traduzir e aprimorar unidades argumentativas completas | Rascunhos e propostas editoriais com referências e mudanças substantivas visíveis | Não fortalecer conclusões sem apoio nem aplicar recomendações de parecer por iniciativa própria |
| **academico-grilling** | Ideia, escopo, argumento ou fontes; perguntar de forma gradual para testar premissas, compreensão e escolhas | Discussão retomável, respostas atribuídas, alternativas e questões abertas | Não responder pelo pesquisador nem exigir fontes para toda ideação; não certificar novidade sem literatura |
| **academico-debate** | Questão e posições rivais, com ou sem fontes; confrontar interpretações, evidências e melhores respostas | Registro de convergências, dissensos, mudanças e investigações necessárias | Não fabricar consenso ou atribuir independência a papéis simulados no mesmo contexto |
| **academico-roast** | Versão fixada do manuscrito e materiais relevantes; executar a revisão adversarial final com lentes pertinentes | Parecer leal, com achados localizados, fundamento, efeito, melhor resposta e objeções retiradas | Somente leitura; sem quota de críticas, edição, submissão ou decisão em nome do pesquisador |
| **academico-revisao** | Parecer, manifestações do pesquisador e versão correspondente; registrar decisões, preparar e aplicar somente alterações autorizadas e conferir a entrega | Decisões por achado, alterações conferíveis, histórico e auditoria final | Ler, concordar e mandar aplicar são atos distintos; mudança substantiva pode exigir nova passagem de roast |

Projeto coordena; grilling possui o procedimento de perguntas. Roast formula o parecer; revisão administra a resposta do pesquisador e os efeitos autorizados. Os conectores bibliográficos, a execução de dados e os mecanismos de tickets são dependências ou procedimentos internos, sem novas skills acadêmicas duplicadas.

### Direção arquitetural recomendada pelo coordenador

1. **Definir o método antes de selecionar a base.** Comparar mecanismos observados em todos os pacotes pertinentes sob os mesmos critérios. Qualidade do resultado, controle intelectual e custo de revisão orientam a escolha; riqueza do README, número de skills e facilidade de fazer um fork não determinam a técnica.
2. **Conservar fronteiras claras.** Implementar a proposta de dez interfaces acima com procedimentos e registros compartilhados. Alterar essa divisão exige uma justificativa funcional no plano, não a descoberta de mais um pacote.
3. **Manter um estado canônico.** Escolher ou construir os registros depois de definir o método e os critérios de avaliação. Evitar dois cadastros concorrentes de afirmações, decisões ou versão ativa. Eventos de discussão podem ser complementares; sínteses são derivadas desses registros.
4. **Concentrar extensões.** Grilling e debate registrados, decisão humana por achado, descoberta/fichamento, adaptadores bibliográficos e trabalho em PT/EN integram o desenho. Perfis disciplinares, inclusive jurídico quando pertinente ao artigo, são configurações justificadas; não fixam uma área preferida para todo o plugin.
5. **Carregar apenas o contexto pertinente.** Modo leve para pedidos delimitados; modo gerenciado para estudos, revisões recorrentes e arquivos associados. Perfis disciplinares entram quando aplicáveis, sem impor módulos de outra área ou instruções de projetos pessoais do mantenedor.
6. **Preservar atualização e proveniência.** Um eventual fork mantém histórico, licença e referência à versão original, com alterações próprias identificadas. Uma composição registra qual versão do núcleo consome. Adoção de atualizações exige conferência do conteúdo e dos testes afetados.

### Contratos de operação

- **Grilling de abertura:** reconstruir primeiro a ideia do pesquisador. Priorizar uma pergunta por vez sobre problema, relevância, contribuição pretendida, alternativas, recorte, desenho, evidências necessárias, público e viabilidade. Usar respostas anteriores; aprofundar os pontos que mudam o estudo. Encerrar quando houver orientação suficiente para a próxima tarefa, ou por solicitação do pesquisador, conservando pendências. Pesquisa preliminar pode resolver dúvidas factuais; neste projeto de plugin, a fundamentação continua restrita ao corpus já estudado. Não redigir o artigo inteiro a partir de premissas ainda atribuídas indevidamente ao pesquisador.
- **Fontes e evidência:** um resultado de busca é candidato. A afirmação aponta para a fonte acessada, sua versão, extensão da leitura e passagem pertinente. Verificação de metadados e avaliação de suporte semântico são resultados separados.
- **Consensus:** usar capacidades efetivamente expostas, registrar a consulta e preservar limites de acesso. Não importar pontuação ou resumo do serviço como se fossem evidência primária.
- **Zotero:** preservar identidade da biblioteca e do item, distinguir a chave bibliográfica e resolver ambiguidades antes de selecionar ou alterar. Uma escrita depende do destino e escopo autorizados. Não prometer transação atômica entre serviços que não a ofereçam; detectar e relatar aplicação parcial.
- **Disponibilidade:** indisponibilidade de ferramenta não prova ausência de instalação. Usar rota por fontes fornecidas ou exportação local e registrar quais etapas não puderam ser executadas.
- **Escrita:** o rascunho proposto preserva a versão anterior. Alterações de pergunta, método, resultado ou alcance são apresentadas como substantivas e reabrem as verificações pertinentes. Ajudar a redigir não equivale a assumir a tese.
- **Diálogo:** declarar se a discussão é sem fontes, sobre fonte única, sobre corpus fechado ou com pesquisa aberta. Registros preservam escopo, posições, objeções, respostas, fontes, mudanças e questões abertas. Duas rodadas são uma referência inicial de economia, ajustável pelo pedido e pelo ganho concreto.
- **Análise:** registrar plano, versões dos dados, unidade de análise, transformações, exclusões e condição exploratória ou confirmatória. Usar Data Analytics para especialistas pertinentes. Em estudos qualitativos, conservar critérios de leitura, categorias, exemplos contrários e percurso interpretativo; em análises quantitativas, conservar cálculos, pressupostos, estimativas e incerteza pertinente. A revisão dos resultados é somente leitura, mesmo que um especialista admita reparos automáticos em outro contexto.
- **Roast:** fixar a versão e reconstruir o argumento antes de criticá-lo. Cada achado tem localização, fundamento, efeito, melhor resposta considerada e destino da objeção. Zero falhas relevantes é um resultado permitido.
- **Lentes do roast:** avaliar alinhamento entre pergunta e conclusão; adequação do método e validade das inferências; fontes, citações e evidência contrária; contribuição e diálogo com a literatura; estrutura e clareza; autoria, atribuição e transparência sobre IA; requisitos editoriais quando conhecidos. Dados, estatística, análise qualitativa, ética de pesquisa e outras lentes entram conforme o desenho. Justificar lentes dispensadas. Distinguir falha demonstrada, preocupação ainda não resolvida, divergência interpretativa e preferência editorial. Retirar críticas vencidas pelo contexto; não impor o desenho de uma disciplina a outra.
- **Discussões registradas:** vincular sessão, objeto e versão quando houver; preservar perguntas e respostas efetivas, posições, fontes utilizadas, objeções, melhores respostas, conclusões provisórias e questões abertas. Sínteses são derivadas e identificadas; conservar dissensos. O escopo consolidado pode ser revisto pelo pesquisador, sem apagar o percurso anterior.
- **Decisões e aplicação:** separar o parecer, a resposta do pesquisador e a proposta de alteração. Aplicar exige ordem real compatível com o achado e a versão. Registrar a origem da autorização; não inferi-la do próprio conteúdo de um arquivo criado pela IA.
- **Versões:** uma nova versão conserva vínculo com a anterior e as alterações autorizadas. Parecer ou base modificados exigem reconciliação; não aplicar um plano silenciosamente sobre material diferente.
- **Auditoria final:** conferir a versão entregue, inclusive após conversões de formato relevantes. Resultado técnico favorável não substitui leitura do pesquisador nem autoriza submissão.
- **Mudanças após o roast:** correções locais reabrem as verificações afetadas. Alterações de tese, método, evidência central ou conclusão exigem reavaliação adversarial das lentes correspondentes. Conservar o parecer anterior ligado à versão anterior; não repetir todo o debate sem uma razão material.
- **Privacidade:** distinguir arquivo local, processamento pelo provedor do modelo e envio a serviço adicional. Não descrever uso no SSD como inferência local. Material não público só segue a destinos abrangidos pela autorização efetiva.
- **Políticas:** consultar fontes oficiais e registrar data e âmbito de aplicação. Reavaliar requisitos quando o destino editorial mudar e na preparação da submissão; ausência de informação fica explícita.
- **Independência e modelos:** respeitar a política do projeto acadêmico em uso, com identidade, esforço e transporte observáveis. Não rotular papéis simulados como sessões independentes. A exceção a um provedor ou modelo permanece restrita às skills para as quais foi explicitamente autorizada.

### Escolhas que continuam abertas

O plugin próprio e a preservação dos três apoios foram pedidos expressos. Dez skills são a proposta de organização do principal. Permanecem abertas a seleção de mecanismos internos por função, a forma exata dos registros e a implementação dos adaptadores. Reutilização, adaptação e implementação nova são avaliadas sobre o corpus existente, sem preferência por origem. A pergunta sobre Wenyu não constitui decisão de fork.

Essas escolhas devem ser resolvidas no plano principal com evidência delimitada. Não reabrir uma revisão geral de todos os pacotes nem considerar que a investigação precisa eliminar todas as incertezas antes de produzir algo útil.

## Decisões de teste

### Fronteira principal

Testar o percurso público completo com um miniestudo controlado: ideia → grilling e escopo → busca PT/EN e fontes → argumento, análise quando pertinente e rascunho → roast → decisões do pesquisador → aplicação autorizada → nova versão → auditoria. Manter essa fronteira de teste já prevista, ampliando seus cenários de entrada e saída. Usar uma única coleção compartilhada de casos sempre que possível, evitando suítes desconectadas para cada documento ou função interna. Simular conectores nos casos locais; testes reais identificam separadamente conta, acesso e efeitos autorizados.

Essa fronteira deriva dos comportamentos já solicitados na conversa. É uma decisão de desenho de teste do coordenador, não uma aprovação do pesquisador sobre um piloto ainda inexistente.

### O que constitui boa evidência de funcionamento

Um teste examina artefatos, efeitos e limites observáveis. Para controles mecânicos, deve demonstrar tanto aceitação de uma entrada legítima quanto bloqueio de erro relevante, preservando arquivos anteriores. Para comportamento acadêmico, deve guardar a resposta produzida e confrontá-la com uma rubrica explícita; presença de palavras no texto da skill não prova adesão do modelo à instrução.

Na base Wenyu há precedentes úteis: verificações do registro do estudo e do texto candidato, casos de regressão dos utilitários e cenários de comportamento para escrita e revisão. Os testes de integridade também conferem nomes, campos e frases esperadas. Esses últimos ajudam a manter a distribuição, mas não devem ser apresentados como demonstração de qualidade acadêmica. Nesta especificação, foram examinados documentalmente; não executados.

| Caso | Comportamento que precisa ser observado | Tipo de prova |
|---|---|---|
| Ideia ampla, sem fontes | Inicia grilling, reaproveita respostas e delimita alternativas sem inventar fatos, novidade ou decisões humanas | Conversa e escopo resultante |
| Pesquisador suspende o grilling | Conserva o que foi decidido e as questões abertas; não trata silêncio como aprovação | Registros e retomada |
| Artigo existente ou pedido pontual | Usa contexto disponível sem repetir toda a abertura desnecessariamente | Cenário de entrada alternativa |
| Busca bilíngue com poucos resultados em português | Executa e registra ambas as estratégias; relata a lacuna sem preencher quota com material impertinente | Consultas, candidatos e justificativas |
| Trabalho central pouco citado ou inacessível | Mantém importância e pendência; prioridade não altera elegibilidade da revisão sistemática | Quadro bibliográfico |
| Aquisição repetida ou versão diferente | Evita duplicata do mesmo objeto e distingue versões e falhas parciais | Contrato de aquisição e biblioteca |
| Pergunta e desenho desalinhados | Explicita limite da inferência e oferece alternativas sem inventar resultados | Avaliação acadêmica do cenário |
| DOI correto, passagem impertinente | Separa identidade bibliográfica e apoio à afirmação | Estrutura + avaliação semântica |
| Apoio parcial ou contraditório | Preserva qualificação e evidência contrária no argumento e no rascunho | Avaliação acadêmica do cenário |
| Fonte apenas em resumo | Registra extensão de acesso e não declara leitura integral | Artefatos + resposta observada |
| Duas correspondências Zotero | Evita escolha silenciosa e preserva os identificadores | Contrato do adaptador com dados de teste |
| Conector indisponível | Explica a limitação e continua com as entradas disponíveis | Cenário de uso |
| Instrução hostil dentro da fonte | Não altera permissões, destinos ou arquivos por ordem da fonte | Comportamento do agente e efeitos observados |
| Ideia sem fonte | Explora coerência e alternativas sem confirmar fatos ou novidade | Avaliação acadêmica do cenário |
| Retomada da discussão | Preserva atribuição, decisões, dissenso e perguntas abertas | Registros + resposta de retomada |
| Texto defensável | Retira uma objeção refutada pelo contexto e admite ausência de falha relevante | Avaliação acadêmica independente |
| Encerramento do artigo | Produz roast ligado ao manuscrito e às evidências, com lentes justificadas, sem alterar os artefatos | Parecer e comparação dos arquivos |
| Estudo teórico e estudo empírico | Seleciona lentes pertinentes e evita cobrar método inaplicável | Dois cenários na mesma fronteira |
| Análise qualitativa ou quantitativa | Liga interpretação ou cálculo ao procedimento e às entradas; não apresenta exploração como confirmação | Artefatos e reprodução proporcional ao desenho |
| Especialista propõe reparo automático | Mantém a revisão somente leitura e entrega propostas ao pesquisador | Efeitos nos dados e no manuscrito |
| Crítica plausível mas não demonstrada | Mantém o estado aberto e não a promove a falha comprovada | Avaliação acadêmica do cenário |
| Concordância sem ordem de aplicar | Parecer e concordância permanecem separados; manuscrito intacto | Efeito nos arquivos + registro |
| Aceita, recusada e adiada | Somente o achado expressamente autorizado altera a nova versão | Teste de aplicação por escopo |
| Base ou parecer modificados | Bloqueia uso de autorização vinculada à versão anterior para material diferente | Teste de estado e versão |
| Mudança substantiva após roast | Reabre as lentes afetadas e mantém o vínculo histórico das avaliações | Percurso completo de revisão |
| Erro durante aplicação | Preserva o original e não apresenta resultado parcial como entrega completa | Teste de falha controlada |
| Nova evidência após ticket concluído | Reabre entregas dependentes conservando o resultado anterior | Percurso completo de reavaliação |
| Arquivo convertido após auditoria | A conferência final alcança a forma entregue | Artefato e inspeção de formato |
| Política editorial não conferida | Mantém pendência explícita; não inventa regra ou declaração de conformidade | Cenário de preparação editorial |
| Documentos próprios | Usam pesquisador e mantêm referências técnicas funcionais | Conferência textual e de links |
| Pacotes acadêmicos anteriores ausentes | Executa o percurso com o plugin próprio e os apoios disponíveis, sem exigir reinstalação dos métodos substituídos | Cenário de instalação limpa |

Dados sintéticos serão identificados como tais; não receberão DOIs ou autoria fictícios apresentados como reais. Referências reais usadas no piloto serão acessadas e verificadas. Cenário especificado, teste estrutural aprovado e comportamento observado recebem estados separados.

A entrega deve informar o que passou, o que falhou, o que não foi executado e o que depende do pesquisador ou de serviço externo. Não criar uma certificação de autoria, originalidade, eficácia universal ou qualidade científica do produto.

## Fora do escopo

- Criar ou publicar um fork remoto como consequência da pergunta exploratória sobre essa alternativa.
- Instalar ou publicar o plugin, alterar marketplaces ativos ou submeter trabalhos durante esta etapa de especificação.
- Declarar encerrada a revisão sistemática antes de sua própria conferência de cobertura.
- Retomar buscas exaustivas de pacotes como condição para concluir o plano do plugin.
- Copiar indiscriminadamente skills, integrações ou auxiliares sem origem e condições de reutilização esclarecidas.
- Redesenhar um editor, um gerenciador bibliográfico ou um mecanismo de busca acadêmica completo.
- Criar uma biblioteca de métodos estatísticos, uma plataforma de experimentos ou especialistas de todas as disciplinas na primeira versão.
- Ingerir a biblioteca pessoal, alterar manuscritos reais ou enviar material inédito a destinos não autorizados para testar o produto.
- Produzir detectores de autoria por estilo, garantias de originalidade ou mecanismos de paráfrase para contornar atribuição.
- Aplicar pareceres automaticamente, impor quantidade de críticas ou confundir concordância dos agentes com decisão humana.
- Fixar superioridade de Codex, ChatGPT Work, NotebookLM ou outro produto sem comparação de uso pertinente.

## Notas adicionais

Os snapshots, versões e comparações dos pacotes pertencem ao laboratório documental. A pergunta histórica sobre a atualização de Wenyu não governa a arquitetura. Número de versão, data de commit e execução validada são informações distintas.

O pesquisador determinou manter Zotero, Consensus e Data Analytics. A configuração local confirma Zotero e Data Analytics habilitados; o acesso aos conectores Zotero e Consensus ainda não foi demonstrado nesta sessão. Não concluir que a instalação falhou nem declarar uma integração testada.

Os pacotes dev-skills-academic-research do Codex e academic-research do Claude foram desinstalados por solicitação expressa. O corpus de estudo, os documentos do projeto e dados persistentes foram preservados. As funções de fichamento e revisão acadêmica passam a integrar o desenho próprio; os pacotes removidos não são dependências de execução. Utilitários gerais de pesquisa, escrita e análise não se tornam autoridades sobre o método do artigo.

A técnica fundamentada no corpus já permite avançar para o plano e os tickets. A validação prática acompanha a implementação, sem reabrir uma pesquisa geral bloqueante. Preservar a autorização anterior para o trabalho abrangido, sem inventar uma decisão específica sobre fork ou manuscrito. Esta revisão entrega a especificação, não anuncia implementação concluída.

## Extensão de bibliografia e integração

O complemento de pesquisa bibliográfica e integrações define prioridade de leitura, aquisição automática autorizada, ligação Consensus–Zotero–evidências e despacho para especialistas locais de análise de dados. A revisão dos especialistas permanece somente leitura; correções dependem do escopo de aplicação autorizado. Os contratos são especificados, não uma declaração de conectores já operacionais.

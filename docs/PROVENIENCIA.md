# Procedência dos mecanismos

## Escopo deste registro

O plugin foi implementado a partir da especificação e dos tickets deste repositório. O laboratório adjacente `academic-research-lab` forneceu um corpus documental congelado e uma síntese de mecanismos candidatos. Seus experimentos ficaram com estado `proposed-not-run`; eles não são provas de comportamento do plugin e não autorizaram incorporação de código ou texto.

Desde a versão 3.3.0 o produto tem licença própria, no arquivo `LICENSE` da raiz: MIT com restrição de uso não comercial. As licenças das fontes examinadas não licenciam o plugin inteiro. Se houver incorporação literal futura, a origem, a licença aplicável ao componente, o aviso e as alterações terão de acompanhar aquela parte específica.

O rastreio abaixo distingue:

- **referência documental**: material lido para conhecer um mecanismo;
- **inspiração ou adaptação conceitual**: o princípio foi reescrito nos contratos próprios do projeto;
- **adaptação de material do pesquisador**: conteúdo fornecido pelo titular foi convertido para uma representação delimitada;
- **reprodução literal**: bytes ou expressão de terceiro copiados para o produto.

Em um snapshot de trabalho anterior à integração concorrente, não foi identificada reprodução literal dos componentes externos enumerados abaixo. Naquele snapshot, uma triagem auxiliar comparou linhas normalizadas de ao menos 100 caracteres nos módulos, scripts e skills com os dez representantes principais congelados: 390 linhas do produto, 308 linhas únicas das referências e zero coincidências exatas. Os números não descrevem uma varredura do código final. Esse controle ajuda a localizar cópia evidente; não substitui a reconciliação final, auditoria jurídica nem prova independência criativa.

## Bases históricas preservadas

O registro inicial de insumos, localizado em `docs/baseline/inputs.json` no repositório de desenvolvimento e excluído da distribuição operacional, fixa os hashes e o papel de cada documento. Os três arquivos de planejamento abaixo devem ser resolvidos no commit-base `15bad90c8bedceb1d80c32bf7d3aa50b58b8128a`; seus hashes históricos não são atualizados para acompanhar o estado atual do worktree.

| Documento no commit-base | SHA-256 histórico | Papel |
|---|---|---|
| `PLANO-METODO-ESCRITA-IA.md` | `6c3323324f467e6846f36407bb73ac584887903dd77cfe4fef2996681ac98f19` | requisitos fornecidos pelo projeto |
| `.scratch/plugin-v01/spec.md` | `5777fdcf9990efe36cc24336a8960ceae21f87a1cedfd4a2dee2a8b2a06cd075` | especificação inicial (retirada do repositório; consta do histórico do Git) |
| `docs/superpowers/plans/2026-09-12-plugin-v01-tickets.md` | `ff8318ec62d6b78e9595c7b247813cce81bedccc7667281ec9614c32c1df3fff` | plano de implementação (retirado do repositório; consta do histórico do Git) |

O dossiê do laboratório foi lido no hash `d615ea2be3fa17be24921e27222ae927d4731f80d8c1b8698eb29e5846595f02`. O próprio dossiê declara síntese provisória e `implementation_status: not-authorized-by-this-recommendation` para as recomendações. Hash identifica bytes examinados; não prova validade científica, licença de outro componente ou execução.

## Fontes documentais e licenças específicas

| ID | Arquivo congelado | Commit e SHA-256 | Termos observados | Uso neste produto |
|---|---|---|---|---|
| D01 | Wenyu Chiou, `skills/academic-writing-skills/SKILL.md` | `d72dae7b966d28c8f3c67edae229fe5a916d533e`; `58c06d7b359a8cd41aa7a0c75024b7bb1f7403c7778a7cdcb71b645c2c527ea9` | licença MIT na raiz, hash `1e034229fd46b8a7748bce109e3bcc078e180bb05e276e513039e2b9a990c637`; aviso “Copyright (c) 2026 Wenyu Chiou” | inspiração para distinguir pedido pontual e estudo gerenciado; contratos e implementação próprios |
| D02 | Wenyu Chiou, `skills/paper-review/SKILL.md` | mesmo commit; `6432e3140c697a9e5e82fe8b5db3ab08739f9c1876b6666c66ae233023c7ae4b` | mesma licença e aviso de Wenyu Chiou | inspiração para crítica por lentes e melhor defesa; sem texto ou código copiado |
| D03 | Imbad0202, `academic-paper-reviewer/SKILL.md` | `cfbd2c6f63e51e42a5b9be986e729ec0199d184c`; `771a784f2606b8dd4a0e6c01383fd9e76d10effce3b0aed5cd18f746f63a7530` | CC BY-NC 4.0 na raiz, hash `b3848009d12a173f549ef98d9ee486e64459e8eb5d9f895bff53782b4aa86d7c`; aviso “Copyright (c) 2026 Cheng-I Wu”; nenhuma conclusão jurídica feita | estudo da separação entre parecer e resposta do autor; nenhuma incorporação literal, evitando estender esses termos ao produto |
| D04 | snapshot local Codex, `skills/fichamento/SKILL.md` | sem commit; `f34d2a3a58b16025fdb4b0095c3ff7a331eadeee65c5df9908a94045b3bcd2b5` | licença não localizada no snapshot | estudo do vínculo afirmação–fonte; cópia e redistribuição desse componente não foram usadas |
| D05 | Matt Pocock, `skills/engineering/to-spec/SKILL.md` | `3cca18b368ae95cdbdebbff572ccafa662551015`; `43ad9cf318e5e7d3d1fa360253a37021796dc87a0c2e595ad262661a10f85088` | licença MIT na raiz, hash `0e7ac423bf2c6e223b7c5b156f8cf72da49d748e56a1641402c31f22ad07dbb5`; aviso “Copyright (c) 2026 Matt Pocock” | inspiração para entregas delimitadas e dependências; estados acadêmicos e código são próprios |
| D06 | Matt Pocock, `skills/productivity/grilling/SKILL.md` | mesmo commit; `10ff989e7498b23b5acb49d5048f11dcd906757d2f79c5cdf8a00001381296f2` | mesma licença e aviso de Matt Pocock | inspiração para perguntar por lacunas; o grilling acadêmico adaptativo e seu registro foram escritos neste projeto |
| D07 | Orchestra Research, `22-agent-native-research-artifact/research-manager/SKILL.md` | `773a52944ba4747a18bd4ae9ade53fff041adcbc`; `f78da7627ac09a4be398ea4363fc7b8753b2dcb22bc961c5059395e33ef3ef2c` | licença MIT na raiz, hash `80b5899a9ab121a2d4aae63724f0c11defba7f23da487086932bb9abfb0f2a00`; aviso “Copyright (c) 2025 Claude AI Research Skills Contributors” | inspiração para memória retomável; modelo de eventos, versões e procedência é próprio |
| D08 | K-Dense, `.claude/skills/hypothesis-generation/SKILL.md` | `0c7260603be3de4dd5161565ab92e85b31c45eb5`; `03988141652207b38838a5f1d494297f7db715e496b1623f7880e417ad0ce3c4` | licença MIT na raiz, hash `6ea149808a174cbe116b4726cd06fe251d91eb9277c2842339c7ae14c4bc8523`; aviso “Copyright (c) 2025-2026 K-Dense Inc.” | inspiração para registrar a ideia do pesquisador antes de expansões; não é apresentada como garantia de originalidade |
| D09 | snapshot local `codex-zotero/skills/zotero/SKILL.md` | sem commit; `2053f1c8a7dc93265e9e68d51007627e6111567372057607636c2c74f1ab8f72` | licença não localizada no snapshot | contrato estudado; nenhum código Zotero copiado e nenhuma biblioteca pessoal incluída |
| D10 | OpenAI plugins, `plugins/consensus/.codex-plugin/plugin.json` | `1dc195897af4161d039b80d8471ec0a10c9bbc89`; `f7e7b7306450568238264c4aebc57423f408b3f0f331dc285819bc1b724bd217` | licença não declarada nos arquivos adquiridos do componente | formato e capacidade estudados; nenhum manifesto, integração ou resultado do Consensus foi copiado |

O laboratório também registrou termos mistos no repositório K-Dense Scientific Agent Skills: a licença MIT da raiz, hash `09b02a3c9df3053c55531d503357a9c7cde275970e6c3ceaa1ddf5f0e90b40c1`, não cobre automaticamente componentes Office com termos próprios, como `skills/xlsx/LICENSE.txt`, hash `79f6d8f5b427252fa3b1c11ecdbdb6bf610b944f7530b4de78f770f38741cfaa`. Esses componentes não integram o runtime. Os comandos PDF/OCR usados pelo plugin são programas do sistema descritos no [guia de empacotamento](EMPACOTAMENTO.md), não cópias daqueles componentes.

## Aplicação por skill

| Skill | Mecanismos e origem | Natureza da implementação |
|---|---|---|
| `academico-projeto` | D01, D05, D07 e D08 | abertura proporcional, repositório local, eventos e retomada definidos pela especificação própria |
| `academico-grilling` | D06, D07 e D08 | perguntas conduzidas pelo modelo; o CLI só registra pergunta, resposta, suspensão, versão e contexto |
| `academico-debate` | D06 e D07 | discussão por posições e objeções com procedência; papéis simulados ou indisponíveis permanecem explícitos |
| `academico-bibliografia` | D09 e D10; levantamento multibase próprio de 13/09/2026 | protocolo geral por estudo, coleta configurável, ordenação, snowball de uma camada, aquisição e contraste; conectores não são empacotados |
| `academico-fichamento` | D04, o experimento documental EXP-01 e a skill `fichamento-simples` do plugin academic-research do pesquisador, consolidada em 16/09/2026 | reconstrução do texto do autor por trechos literais, leitura integral registrada e síntese final; gates de verbatim, palavra partida, prosa e clareza levados daquela skill para `academic_research/fichamento.py`, com cobertura, leitura integral e vedação de resumo acrescentadas; preservação do original e extensão de acesso; validadores não certificam suporte semântico |
| `academico-argumento` | D01, D05 e D08 | mapa de afirmações, contrapontos, contribuição e roteiro próprios; decisões humanas não são inferidas de JSON |
| `academico-analise` | especificação própria e capacidades Data Analytics do host | coordenação, hashes, resultados, interpretação e revisão separados; nenhuma biblioteca estatística ou skill Data Analytics é redistribuída |
| `academico-escrita` | D01 e guias autorizados do pesquisador no ticket 10 | escrita por unidade e gates próprios; o ruleset é adaptação estruturada dos guias, não cópia de pacote acadêmico externo |
| `academico-roast` | D02 e D03 | crítica leal, melhor defesa, lentes justificadas, estado e classificação final; parecer não aplica alterações |
| `academico-revisao` | D03 e D05 | parecer, decisão, proposta, ordem e nova versão permanecem atos distintos; reabertura não recicla aprovação antiga |
| `academico-formatacao-abnt` | editais ENFAM 13/2026 e 14/2026, diretrizes ENFAM de dissertação v1.7, modelo .docx da ENFAM e NBR remetidas, do acervo do pesquisador, listados em `perfis-abnt-v1.json` com SHA-256 | regras transcritas por documento ENFAM, item e NBR remetida; gerador e conferência de .docx próprios, só com a biblioteca padrão |

Os módulos em `academic_research/`, o wrapper `scripts/academic-research`, o manifesto e os exemplos sintéticos foram produzidos para este repositório. Eles implementam validação estrutural, confinamento de caminhos, hashes, histórico e retomada. Esses controles não certificam autoria humana, validade científica, pertinência, suporte semântico ou identidade declarada em metadados.

## Formatação no padrão ENFAM

As regras de `skills/academico-formatacao-abnt/` foram lidas em 16/09/2026 nos PDFs de `04 - Acadêmico/normas-academicas/fontes/` do vault e no modelo `04 - Acadêmico/mestrado-enfam/entradas/atos-normativos/fontes-pdf/modelo-dissertacao.docx`, identificados por SHA-256 em `references/perfis-abnt-v1.json`: Editais ENFAM 13/2026 e 14/2026, Diretrizes ENFAM de dissertação v1.7, modelo de dissertação da ENFAM, Resolução ENFAM 16/2025, Instrução Normativa ENFAM 7/2025, Resolução ENFAM 25/2025 e as NBR 6022:2018, 6023:2025, 6024:2012, 6028:2021, 10520:2023 e 14724:2024 (versão corrigida de 2025). A nota `04 - Acadêmico/mestrado-enfam/entradas/atos-normativos/diretrizes-elaboracao-tcc.md` transcreve as mesmas diretrizes v1.7. Os documentos não entram no pacote.

A NBR 6023:2025 do acervo é impressão sem camada de texto completa. Os itens citados foram conferidos na imagem das páginas renderizadas (6.3 a 6.10, 7.7.5, 7.7.6, 8.1.1, 8.1.2, 8.6.2, 8.13 e 9.1).

A versão 3.0.0 do ruleset, de 16/09/2026, segue a decisão do pesquisador de adotar um único padrão, o da ENFAM. Saíram o perfil `abnt-artigo`, a hierarquia da NBR sobre o destino, a recusa de perfil que alterasse obrigação da NBR, as marcações de aplicação direta, recomendação, analogia e complemento e o uso da NBR 14724:2024 por analogia nos artigos. Os perfis passaram a `enfam-rejub`, `enfam-coletanea` e `enfam-dissertacao`, e as diretrizes de dissertação voltaram como fonte do perfil próprio. Cada regra cita o documento ENFAM e o item e, quando ele remete a uma NBR, a norma e o item remetidos. A entrelinha é 1,5 em todo o texto dos três perfis, resumo e abstract incluídos, por decisão do pesquisador. O "espaçamento de 1,5 cm entre linhas" dos editais é aplicado como entrelinha 1,5.

## Material do pesquisador e dados de prova

Os Markdown originais do vault, bibliotecas pessoais, manuscritos, PDFs de artigos, credenciais, cookies e workspaces de execução ficam fora do runtime e do pacote. No ticket 10, dois guias do pesquisador foram refinados e aplicados no vault com autorização; os arquivos-fonte continuam fora do plugin. O runtime lê por padrão o ruleset delimitado `skills/academico-escrita/references/gates-escrita-v2.2.json`. A versão 2.1 permanece intacta como histórico. A 2.2 registra o refinamento autorizado em 21/09/2026: literal no dossiê sem transcrição obrigatória no manuscrito e qualificações junto da afirmação pertinente, sem alterar as regras executáveis herdadas da 2.1. A 1.0.2, em `gates-escrita-v1.json`, e a 2.0.0, em `gates-escrita-v2.json`, ficam preservadas como histórico. Em 16/09/2026, a 2.0.0 acrescentou quatro construções proibidas cuja proveniência são os arquivos da skill de prosa jurídica do gabinete, lidos sem alteração e identificados por hash, e a referência `skills/academico-escrita/references/prosa-academica.md`. No mesmo dia, a 2.1.0 aplicou as decisões do pesquisador sobre a revisão independente da régua e recuperou da mesma skill os testes de período longo (B3), enumeração ambígua (B8), cadeias (B9) e cacoete (C6) como alertas de leitura, com o hash da régua revista.

Esse ruleset conserva a proveniência dos guias pelos hashes aplicados `aa9c9b8de49ae5babe6f1fa1820e5bb3d58ae3527b9850b2774ba4c9b4367e20` e `e8a8cbcab9403917ebe0ac0a2854c02a9481c7de6616b786a86189ffc0dfea20`, além das bases históricas `6704d65d08f7771c01bd370dadc9f6752ab000fbfbf239f0b1b86e6ad5dedf7a` e `6dad9007cbe1dfdd3618cd4083902c4cb4133adf2f99091619457669e9655683`. A prova de aplicação em `docs/evidence/ticket-10/vault-application.json`, preservada somente no repositório de desenvolvimento e excluída da distribuição operacional, registra o ato observado; ela e as demais evidências não integram o runtime distribuível.

Os arquivos em `examples/` são exemplos ou fixtures sintéticas do projeto. Eles não são fontes científicas nem reproduções de manuscritos pessoais. `docs/evidence/`, `.scratch/`, o laboratório adjacente e qualquer pasta `estudos/` criada durante uso ou prova ficam excluídos da distribuição operacional.

## Capacidades externas

Zotero, Consensus e as skills Data Analytics pertencem ao host. O plugin descobre seus contratos quando estiverem expostos e conserva indisponibilidade ou pré-requisitos como estado. Presença em catálogo, cache ou configuração não prova conexão. A sessão de implementação registrada em `docs/evidence/execution/connector-inventory.md` não expôs ferramentas Zotero ou Consensus; nenhum dos dois serviços foi chamado ali. O plugin próprio funciona sem reinstalar os pacotes acadêmicos anteriormente removidos.

O levantamento multibase de 13/09/2026 registrou documentação e metadados em `docs/research/2026-09-13-acesso-multibase/`. READMEs e páginas foram usados como documentação, sem execução ou incorporação de código. Os provedores citados são exemplos configuráveis por estudo; não formam whitelist ou dependência embutida no runtime.

## Fichamento de reconstrução

A skill `academico-fichamento` e o módulo `academic_research/fichamento.py` consolidam em 16/09/2026 a skill `fichamento-simples` do plugin academic-research do pesquisador. No mesmo dia, uma revisão adversarial com casos sobre o capítulo de González Pulido (2025) e as decisões do pesquisador sobre cobertura por páginas e sumário, síntese com remissão aos trechos, frase que atravessa página e ordem seleção, leitura integral e síntese levaram aos gates atuais, à evidência de texto integral em `source-add` e na escrita, ao hash de conteúdo no registro e à recusa do Word com gate reprovado. Os casos adversariais e o teste real ficam fora do runtime e do pacote.

# Changelog

## 3.6.0 — 2026-12-04

- O repositório passa a publicar a apostila "IA no trabalho judicial e acadêmico" em `apostila/`, com `versao.json`. A pasta fica fora dos pacotes.
- O README ganha a seção `### Apostila`: ao instalar ou atualizar o plugin, o assistente compara a versão publicada com a cópia do usuário, baixa a nova para a pasta Documentos e avisa o que mudou. `configurar-academico` aplica o mesmo procedimento.

## 3.5.1 — 2026-12-03

- `enfam-organizar`: nova etapa que liga as disciplinas do curso. O script `ligar_disciplinas.py` grava em cada guia a linha para o índice do curso e para os outros guias e confere o catálogo: link sem destino, nota sem link de entrada, nota sem propriedades, guia fora do índice e arquivo com nome quebrado. Obra ou autor presente em mais de uma disciplina passa a ser registrado nos dois guias.

## 3.5.0 — 2026-12-03

- As skills perdem o prefixo `academico-`, que repetia o nome do plugin no menu (`academico-digilex:academico-revisao`). Passam a `analise`, `argumento`, `bibliografia`, `debate`, `enfam-organizar`, `escrita`, `fichamento`, `formatacao-abnt`, `grilling`, `passagens-enfam`, `projeto`, `revisao` e `roast`.
- `academico-configurar` passa a `configurar-academico`, para não colidir com a configuração de outros plugins nos ambientes que não mostram o nome do plugin.
- Os conjuntos de regras já publicados (`gates-escrita` até a 2.3) ficam como estavam.

## 3.4.0 — 2026-12-02

- O plugin passa a se chamar `academico-digilex`, no manifesto de cada ambiente, no marketplace e no repositório (`spirla/academico-digilex`). Os agentes do Claude Code passam a `academico-digilex:executor` e `academico-digilex:advisor`.
- As skills mantêm os nomes `academico-*`, e o auxiliar Python continua `academic_research`. Quem tinha `academic-research-br` instalado remove o antigo e instala o novo.

## 3.3.0 — 2026-12-02

- Licença própria: MIT com uso não comercial, em `LICENSE`, que acompanha os pacotes.
- A fase final de prosa roda em agente próprio, no modelo da linha "Prosa final" de cada ambiente: Opus 5.5 low no Claude Code, GPT-6.1 Sol medium no Codex e Gemini 4 Hydrogen low no Antigravity.
- `academico-enfam-organizar`: nova fase de resumo e ideias-chave de cada nota, feita pelo papel mecânico do ambiente, uma nota por chamada; o script das notas refaz por OCR o PDF cuja camada de texto vem embaralhada.
- README com a tabela de modelos atualizada e a seção de licença.

## 3.2.0 — 2026-12-02

- Pacote preparado para outros pesquisadores: sai sem nome, instituição nem caminho de máquina; os dados de cada um ficam em `orientacoes-academicas.md`, na raiz do segundo cérebro acadêmico, e prevalecem sobre o modelo em branco do pacote.
- Nova skill `academico-configurar`: pergunta por opções, procura o material já existente na máquina, registra os dados do pesquisador e forma o segundo cérebro da formação acadêmica.
- Nova skill `academico-enfam-organizar`: conduz o acesso ao ambiente virtual da ENFAM, baixa o material de todas as disciplinas, guarda cada matéria numa pasta única com nomes padronizados, escreve o guia da disciplina e cria a nota em Markdown de cada material (`scripts/notas_dos_materiais.py`), com índice no guia.
- Delegação em três papéis por harness: redator, advisor e mecânico. No Claude Code o advisor é `claude-opus-5-5` em esforço alto, somente leitura; no Codex há os três agentes em `examples/codex-agents/`.
- Saem do repositório os registros de execução de `docs/evidence/`, os planos de `docs/superpowers/` e `.scratch/plugin-v01/`; as fixtures que os testes usam passam a `tests/fixtures/`.

## 3.1.0 — 2026-11-12

- Fase final de prosa (`references/fase-final-de-prosa.md`): escrita, revisão, fichamento, argumento, debate, análise e roast acionam a skill `humanizer` ao fim do trabalho, antes da entrega, só sobre a prosa própria. Sem a `humanizer` instalada, a skill para e avisa.
- A régua `prosa-academica.md` fica só com a regra do gênero acadêmico: tese e alcance das fontes, roteiro de seções, meta-pesquisa, vocabulário das instruções, argumento lateral, método e limites, lealdade de atribuição e o que não se toca. Frase, léxico, pontuação, contraste, concessão, negação, modalização e metadiscurso genérico passam à `humanizer`.
- Gates de escrita v2.4, com as mesmas regras executáveis e o novo hash da régua; v2.3 fica histórico e imutável.

## 3.0.2 — 2026-11-03

- Roteamento do Codex: o apoio mecânico verificável passa a GPT-6.1 Terra high; TokenEconomizer segue em Terra medium e o roteamento do Claude não muda.

## 3.0.0 — 2026-10-23

- Distribui a execução fora do vault e a limpeza de temporários em pacotes isolados para Claude Code, Codex, Antigravity e Cursor.

## 2.1.0 — 23/10/2026

- Nova skill `academico-passagens-enfam`: pesquisa e comparação de voos, cadastro privado separado de cada viagem, preenchimento em maiúsculas com exceção da justificativa terrestre, conferência dupla dos voos e envio exclusivo pelo pesquisador.
- O empacotador acompanha o conjunto de skills declarado no inventário, permitindo acrescentar a rotina sem fixar a contagem anterior.

## 2.0.1 — 23/10/2026

Execução em temporário fora do vault/OneDrive no macOS e Windows; entrega somente dos produtos finais e limpeza dos registros e intermediários ao concluir.

Histórico geral das versões do plugin `academico-digilex` (até a 3.3.0, `academic-research-br`). Cada entrada registra o que mudou para quem usa o plugin; detalhes de implementação ficam no histórico do Git.

## 2.0.0 — 16/10/2026

- Onze skills passam a executar somente as operações pedidas. Estudo gerenciado, registros estruturados, painéis e etapas encadeadas são condicionais ao produto e à necessidade de retomada.
- Leitura integral, segunda conferência integral do fichamento, passagens literais, localizadores, ressalvas e decisões autorais permanecem obrigatórios no respectivo recorte. Aplicação de lote claramente autorizado dispensa repetição de consentimento por ID.
- Análise qualitativa aceita plano sem dicionário de dados separado. Notas de conferência exigem conteúdo específico, sem mínimo artificial de palavras. Validações de fonte e integridade permanecem.
- Roast avulso aceita política explícita da sessão sem criar estudo. Contratos históricos continuam legíveis; instrução vigente orienta novas operações.
- Distribuição nativa para Antigravity, além dos pacotes isolados de Codex e Claude Code.

## 1.2.0 — 28/09/2026

- Rota de modelos por decisão do pesquisador: um modelo por host, em dois níveis de esforço — Opus 5.5 (`claude-opus-5-5`) no Claude Code e GPT-6 Astra (`gpt-6-astra`) no Codex. Condução, revisão e orquestração em `high`; trabalho delegado de execução verificável em `low`; trabalho em `low` que falha é refeito em `high`. Sol, Luna, `xhigh` e `max` saem das rotas ativas.
- Padrão do plugin sem decisão no estudo: condução e revisão no modelo do host em `high` (`modelo-do-host`). Discussões e pacotes de roast fixados sob o padrão anterior (Sol na condução, Astra na revisão) continuam conferíveis e presos a ele.
- Novo perfil opt-in `academico-intelectual-v2` (`main`, `review`, `worker` e `escalation` em `high`; `mechanical` em `low`, só em classe aprovada ou piloto autorizado). O `academico-intelectual-v1` fica legível no histórico, mas não é mais ativável nem abre pedido, discussão ou pacote novo. O ledger recusa repetir em `low` a correção de unidade iniciada em `low`; `--max-authorized` e os papéis `decisive_worker` e `max` saíram da CLI.
- A distribuição Claude Code passa a trazer os agentes `executor` (`low`) e `revisor` (`high`, somente leitura); o empacotador aceita arquivos próprios de um host (`host_files`).
- Revisões adversariais deixam de ter prazo automático de cancelamento e o ledger aceita o resultado `cancelled`; operações ordinárias mantêm o prazo padrão de 15 minutos.
- Skills: descrições encurtadas e com fronteira explícita entre vizinhas (grilling × debate, argumento × escrita, escrita × revisão, roast × revisão); `SKILL.md` enxutos como roteadores; a revisão de ficha existente passou a `references/revisao-de-ficha.md`; o núcleo ganhou a seção sobre quando a tarefa termina, e saíram pedidos para expor raciocínio.
- Régua da prosa acrescida (prosa por problemas e proposições, seleção de citações diretas, método pelos procedimentos realizados) e gates de escrita v2.3, com as mesmas regras executáveis e o novo hash da régua; v2.2 fica histórico e imutável.
- Grilling oferece alternativas (a), (b), (c) com recomendação fundamentada; o projeto confronta título, pergunta e contribuição com as fontes depois dos fichamentos; leitura em lotes temáticos sem refazer leitura já verificada.
- `AGENTS.md` gerado para o repositório do artigo troca a lista fixa de leitura por leitura conforme a tarefa. `repository-prepare` atualiza sozinho o `AGENTS.md` gerado pelas versões anteriores quando ele não foi personalizado; personalização continua exigindo conciliação.

## 1.1.1 — 21/09/2026

- O validador de fichamentos passa a retirar do corpo títulos técnicos de página e notas acadêmicas numeradas com ponto ou parêntese.
- Continuações bibliográficas sem número, carregadas para a página seguinte antes do novo bloco de rodapés, deixam de contaminar a reconstrução do texto.
- O gate de acesso aceita a seção declarada `Abstract` quando a leitura integral também registra seções observáveis do corpo; resumo isolado continua insuficiente.
- Quatro regressões reproduzem os falsos negativos encontrados na revisão real de Fornasier e Lenaerts, e uma quinta protege um parágrafo legítimo com duas referências legais contra remoção indevida; a suíte completa passa com 397 testes.

## 1.1.0 — em verificação (21/09/2026)

- Núcleo acadêmico comum e adaptadores Codex/Claude separados; cada distribuição recebe somente seu manifesto e materializa o adaptador selecionado em `references/harness.md`.
- Novo empacotador determinístico orientado pelo inventário explícito, com saída sempre nova, recibos SHA-256 não autorreferentes e rejeição de travessia, symlink, arquivo ausente, privado ou alheio ao runtime.
- Inventário atualizado para o controlador de orquestração, gates de escrita v2.2, referências comuns e exportação Word/Zotero; v2.1 permanece histórico e imutável.
- Manifestos Codex/Claude e pacote Python passam a 1.1.0. O manifesto Cursor permanece 1.0.2 e fora desta construção.
- Migração da fonte compartilhada de produção, validação nativa por host, rollback e ativação do perfil intelectual permanecem pendentes de seus gates; a construção não os declara concluídos.

## 1.0.2 — 20/09/2026

- Fichamento explicita seleção de passagens essenciais, esclarecedoras e reutilizáveis como citações, com extensão definida pela unidade da ideia e sem quantidade-alvo.
- Removidos os mínimos editoriais de quinze/três trechos; permanece a exigência de ficha não vazia. Intervalos de três páginas sem citação geram aviso de conferência semântica, sem impor preenchimento.
- Revisão exige preservação da versão anterior, mapa de alterações relevantes, conferência integral de premissas e ressalvas e comparação documentada do corpo completo da ficha com a fonte ou recorte autorizado. Essa comparação não é automatizada pelo CLI.
- Exemplo histórico identificado como ilustração, sem servir de meta de quantidade ou fragmentação. Aprovação dos gates permanece distinta da aprovação semântica.

## 1.0.1 — 16/09/2026

- Gate `cobertura` do fichamento deixa de tratar como título numerado a nota de rodapé, o parágrafo numerado de acórdão, o dispositivo de norma, o cabeçalho corrido e a linha numerada em página ou parte registrada em `ausencias`. Nas fontes reais do primeiro estudo, as reprovações falsas caíram, por exemplo, de 159 para 10 num artigo com notas numeradas e de 49 para 0 num acórdão.
- Campo `recorte` no frontmatter do fichamento: quando o pesquisador decide fichar só parte da obra, o piso de trechos cai de quinze para três, com o restante em `ausencias`.
- Skill de fichamento explicita que a ficha de obra do corpus usa o Markdown do corpus como `fonte`, sem nova conversão.

## 1.0.0 — 16/09/2026

- Régua da prosa acadêmica (`skills/academico-escrita/references/prosa-academica.md`) e gates de escrita v2 e v2.1, com o v2.1 como ruleset operacional; os rulesets v1 e v2 ficam como registro histórico. Escrita, revisão e roast passam a usar a mesma régua.
- Fichamento consolidado em `academico-fichamento` como fichamento de reconstrução do texto do autor, com arquivo, gates, montagem em .docx, registro e relatório de lote (`fichamento-check`, `fichamento-docx`, `fichamento-register`, `fichamento-batch`).
- Fichamento de texto em língua estrangeira: cada trecho, no original, recebe logo abaixo a linha `Tradução:` fiel ao sentido e aos termos técnicos; o gate `traducao` reprova ausência, tradução vazia, fora do lugar, em fonte portuguesa ou com número ou nome ausente do original; o Word a mostra sob a citação e o registro a guarda em `reconstruction.translation`. Na escrita, citação pela tradução leva `tradução nossa`.
- Texto integral comprovado: `source-add --access full_text` exige Markdown do corpus derivado do PDF sem página vazia ou extensão observável mínima; o rótulo sozinho não basta. Resumo e excerto servem à triagem, não sustentam fichamento de reconstrução nem citação na escrita, e a necessidade vai para `pending_citations`.
- Nova skill `academico-formatacao-abnt`, só no padrão ENFAM (perfis `enfam-rejub`, `enfam-coletanea` e `enfam-dissertacao`), com geração, conferência e extração do .docx (`abnt-build`, `abnt-check`, `abnt-extract`). O plugin passa a onze skills.
- Corpus: `additions --researcher-selection` incorpora complementos escolhidos pelo pesquisador sem reabrir a coleta, e `ingest --version-kind` registra o tipo da versão obtida.
- Federação bibliográfica com rota `browser` para o Google Scholar, inclusive bloqueio por verificação registrado como tal.
- Política de modelos por estudo em grilling, debate e roast, integrada à linha principal.
- `ESTADO.md` e `CHANGELOG.md` no repositório de cada artigo, manuais-assistidos e não regeneráveis, para retomada por outra sessão ou agente; `repository-prepare` cria os dois quando ausentes sem sobrescrever existentes.
- Inventário distribuível reconciliado para a 1.0.0, com novo registro de hashes e conferência de cópia isolada.

## 0.1.2 — 14/09/2026

- `corpus ingest --replace --reason` substitui de forma auditável o PDF de uma versão já ingerida: o anterior e seus derivados permanecem, o manifesto registra motivo, data, lotes e hashes, e a conferência técnica reabre.
- Política de modelos por estudo registrada em grilling, debate e roast (integrada em 16/09/2026).

## 0.1.1 — 14/09/2026

- Correção da aquisição: campo vazio de Title ou Subject no `pdfinfo` deixou de ler a linha seguinte e de mandar documentos oficiais à quarentena; o resultado passa a `not_checked`.
- Atualização registrada no Claude Code.

## 0.1.0 — 13/09/2026

- Primeira entrega local das dez skills acadêmicas, com os 17 tickets fechados: abertura e retomada de estudo, repositório do artigo, bibliografia PT/EN com coleta multibase, ranking, snowball de uma camada e Consensus, aquisição com Zotero, corpus PDF/Markdown, fichamento, argumento, análise, escrita, discussão, roast, revisão com decisão e aplicação separadas, e auditoria final.
- Template de metodologia com participação contínua do pesquisador.
- Instalação no Codex, no Claude Code e no Cursor e repositório privado de origem.

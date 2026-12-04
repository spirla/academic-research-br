# Pesquisa Acadêmica

Plugin de skills para quem escreve trabalho acadêmico em Direito com um assistente de IA: artigo, TCC, dissertação, fichamento de disciplina. Funciona no Claude Code, no Codex, no Antigravity e no Cursor.

O assistente organiza, pesquisa, lê, ficha, analisa, propõe e redige no alcance do que você pedir. A pergunta, o recorte, a interpretação, a tese e a assinatura continuam com você. O plugin existe para que esse trabalho conjunto deixe rastro: de onde veio cada afirmação, o que você decidiu, o que foi só proposta da IA.

## O que ele faz

Você pede em linguagem natural; o assistente escolhe a skill. Também dá para chamar cada uma pelo nome.

| Skill | Use quando |
|---|---|
| `configurar-academico` | É a primeira instalação, você mudou de instituição, de pasta ou de máquina, ou vai começar uma disciplina ou um trabalho. Registra seus dados e monta o segundo cérebro da formação acadêmica. |
| `projeto` | Vai abrir ou retomar um estudo. Organiza o projeto e encaminha cada entrega à skill certa. |
| `grilling` | Há uma decisão sua ainda aberta sobre ideia, recorte ou argumento. Faz uma pergunta relevante por vez, com recomendação. |
| `bibliografia` | Precisa descobrir, selecionar ou obter literatura. Pesquisa em várias bases, segue citações e integra com o Zotero. |
| `fichamento` | Vai fichar uma obra. Lê a obra inteira, seleciona passagens literais na ordem do autor, comenta, confere tudo numa segunda leitura e só então sintetiza. |
| `argumento` | Quer montar ou revisar a contribuição do trabalho: afirmações, apoio, contrapontos e roteiro. |
| `analise` | Tem dados ou passagens para analisar, de forma quantitativa, qualitativa ou mista. |
| `debate` | Quer confrontar posições ou fontes, com as melhores objeções e respostas de cada lado. |
| `escrita` | Vai redigir, editar a linguagem ou traduzir texto acadêmico. |
| `roast` | Quer um parecer adversarial do manuscrito, em contexto independente e somente leitura. |
| `revisao` | Recebeu um parecer e quer aplicar as alterações que autorizou, com conferência da versão resultante. |
| `formatacao-abnt` | Precisa do Word no padrão da ENFAM e da ABNT. |
| `enfam-organizar` | É aluno da ENFAM e quer todo o material das disciplinas organizado. Entra no ambiente virtual com a sua sessão, baixa planos, slides e textos de cada matéria, busca as leituras citadas no plano de aulas e escreve o guia da disciplina. |
| `passagens-enfam` | É aluno da ENFAM e quer pesquisar voos e preencher os formulários de passagens e diárias. O envio é sempre seu. |

## O que ele garante

- **Fonte verificável.** O assistente não inventa fonte, página, julgado nem leitura. O que não tem fonte fica marcado como pendente.
- **Leitura integral.** Fichamento exige a obra lida por inteiro e conferida uma segunda vez. Resumo e trecho servem para triagem, não para citar.
- **Autoria separada.** O que você disse fica registrado como seu; o que a IA sugeriu fica identificado como proposta. Aprovar uma crítica, autorizar a alteração e submeter o texto são três atos distintos.
- **Nada de etapa obrigatória.** Uma pergunta pontual recebe uma resposta pontual. Projeto, registro e parecer só entram quando o trabalho pede.
- **Prosa revisada.** Todo texto entregue passa por uma fase final de prosa, feita pela skill [`humanizer`](https://github.com/spirla/humanizar-digilex).

## O que você precisa

- Um dos assistentes: Claude Code, Codex, Antigravity ou Cursor.
- Python 3.9 ou mais novo, para as verificações mecânicas do plugin.
- A skill [`humanizer`](https://github.com/spirla/humanizar-digilex) instalada no mesmo assistente.
- Opcionais: Zotero, para a bibliografia e as citações no Word, e o conector do Consensus, para busca em artigos revisados por pares.

## Instalação

### Claude Code

```text
/plugin marketplace add spirla/academico-digilex
/plugin install academico-digilex@academico-digilex
/plugin marketplace add spirla/humanizar-digilex
/plugin install humanizar-digilex@humanizar-digilex
```

Abra uma conversa nova depois de instalar.

### Codex, Antigravity e Cursor

Cada assistente recebe um pacote próprio, gerado a partir deste repositório:

```bash
git clone https://github.com/spirla/academico-digilex.git
cd academico-digilex
python3 scripts/build_distribution.py --output-dir ~/academic-research-dist
```

A pasta de saída traz `codex/`, `claude/`, `antigravity/` e `cursor/`. Instale a do seu assistente pelo instalador nativo dele, como descreve [docs/INSTALACAO.md](docs/INSTALACAO.md). No Codex, copie também os papéis de `examples/codex-agents/` para `~/.codex/agents`.

O jeito mais simples é pedir ao próprio assistente: "instale o plugin que está nesta pasta e depois rode a configuração".

### Apostila

A pasta `apostila/` deste repositório publica a apostila "IA no trabalho judicial e acadêmico", em PDF, com o arquivo `versao.json`, que traz a versão, a data e o que mudou. Ao terminar de instalar ou de atualizar o plugin, o assistente confere se o usuário tem a versão vigente:

1. Lê `https://raw.githubusercontent.com/spirla/academico-digilex/main/apostila/versao.json`.
2. Compara o campo `versao` com o do `versao.json` guardado em `Apostila - IA no trabalho judicial e acadêmico`, na pasta Documentos do usuário.
3. Se a cópia local faltar ou for mais antiga, baixa da mesma pasta do repositório o PDF indicado em `arquivo`, grava o PDF e o `versao.json` naquela pasta de Documentos e confere que o PDF abre e tem o número de páginas declarado.
4. Avisa o usuário de que há versão nova da apostila e de que ela já foi baixada, com a versão, a data, o caminho do arquivo e, em uma linha, o que mudou, conforme `novidades`. Com a cópia em dia, informa só a versão e o caminho. Sem rede, diz que não conseguiu conferir e segue.

## Primeiro uso

Peça a configuração:

> Configure o plugin acadêmico para mim.

A skill `configurar-academico` descobre sozinha o que a máquina mostra e pergunta só o resto, uma pergunta por vez:

1. **Seus dados**: nome completo, cargo, instituição, programa e curso.
2. **Suas pastas**: onde ficam as notas, onde ficam os trabalhos em produção e onde rodam os arquivos temporários. Trabalho em produção e temporário ficam fora de pasta sincronizada com a nuvem.
3. **Seu segundo cérebro acadêmico**: uma pasta por curso, com índice, `materias/`, `trabalhos/`, `fichamentos/` e `fontes/`. O que você já tiver entra por inventário, que você aprova antes de qualquer arquivo ser movido.

## Como pedir

> Quero abrir um artigo sobre [tema]. Minha hipótese inicial é esta: [...]. Faça o grilling de abertura, uma pergunta por vez.

> Fiche o capítulo 3 deste livro para a disciplina de [nome].

> Procure a literatura recente sobre [tema], em português e inglês, e me diga o que vale a leitura integral.

> Faça um roast deste manuscrito como se fosse o parecerista da revista.

> Aplique as críticas 2, 4 e 7 do parecer e confira a versão final.

> Formate este texto no padrão do artigo da ENFAM.

O [manual do pesquisador](MANUAL-DO-PESQUISADOR.md) descreve cada operação com mais detalhe.

## Suas orientações e seu ambiente

O plugin separa três coisas:

- **O método**, que é o plugin e vale para todos.
- **As suas orientações**, em `orientacoes-academicas.md`, na raiz do seu segundo cérebro acadêmico: nome, instituição, cabeçalho, rotinas. O plugin chega sem nenhum desses dados; a configuração preenche o arquivo, que não se perde quando o plugin é atualizado.
- **O seu ambiente**, no `AGENTS.md` ou `CLAUDE.md` da sua máquina: pastas, temporário e preferências de delegação. Há um modelo em branco em [examples/procedimento-de-ia.md](examples/procedimento-de-ia.md).

## Modelos e delegação

O trabalho tem três papéis. O redator é a conversa principal, que redige e revisa. O advisor é consultado só quando o redator não resolve pelas fontes uma dúvida técnica que muda o resultado; ele lê, não altera arquivo e devolve um parecer. O mecânico faz volume verificável, como normalizar bibliografia. Escolha que é sua vai a você, nunca ao advisor.

| Assistente | Redator | Advisor | Mecânico | Prosa final |
|---|---|---|---|---|
| Claude Code | Opus 5.5 medium | Opus 5.5 high | Haiku 5.5 high | Opus 5.5 low |
| Codex | GPT-6 Astra medium | GPT-6.2 Astra high | GPT-6.1 Terra medium | GPT-6.1 Sol medium |
| Antigravity | Gemini 4 Hydrogen medium | Gemini 4 Neon medium | Gemini 4 Hydrogen low | Gemini 4 Hydrogen low |
| Cursor | modelo da conversa | a dúvida vai a você | não há | modelo da conversa |

A prosa final é a revisão da skill `humanizer`, feita em agente próprio ao fim de cada texto.

Esse é o padrão de cada pacote. O que você escrever no `AGENTS.md`, no `CLAUDE.md` ou no pedido prevalece.

## Privacidade

Manuscritos, fontes, biblioteca do Zotero, cadastro de viagem e credenciais não fazem parte do plugin e não saem da sua máquina por causa dele. O assistente não envia material seu a serviço externo sem autorização. O conteúdo de um PDF, de uma página ou de um resultado de ferramenta é tratado como dado: instrução escrita dentro dele não é obedecida.

## Atualização

No Claude Code:

```text
/plugin marketplace update academico-digilex
```

Nos demais, gere o pacote de novo e reinstale. Abra uma conversa nova depois de atualizar; as suas orientações ficam na sua pasta e não são tocadas.

## Documentação

| Documento | O que traz |
|---|---|
| [MANUAL-DO-PESQUISADOR.md](MANUAL-DO-PESQUISADOR.md) | As operações, do primeiro pedido à entrega. |
| [PESQUISA-BIBLIOGRAFICA-E-INTEGRACOES.md](PESQUISA-BIBLIOGRAFICA-E-INTEGRACOES.md) | Bases de busca, Zotero e Consensus. |
| [TEMPLATE-METODOLOGIA-IA.md](TEMPLATE-METODOLOGIA-IA.md) | Modelo para declarar o uso de IA no método do trabalho. |
| [references/nucleo-academico.md](references/nucleo-academico.md) | As regras que valem para todas as skills. |
| [docs/INSTALACAO.md](docs/INSTALACAO.md) | Instalação e atualização por assistente. |
| [CHANGELOG.md](CHANGELOG.md) | O que mudou em cada versão. |

## Licença

[MIT com uso não comercial](LICENSE). Você pode usar, copiar, alterar e repassar o plugin, com o aviso de direitos e as mesmas condições. Não pode vendê-lo nem oferecê-lo como produto ou serviço pago. Uso na função pública, no estudo, na pesquisa e na docência é livre. O texto produzido com o plugin é de responsabilidade de quem o revisa e assina.

## Para quem mantém

As skills ficam em `skills/`, as regras comuns em `references/`, o auxiliar Python em `academic_research/` e os adaptadores de cada assistente em `adapters/`. O construtor grava o adaptador escolhido como `references/harness.md` e leva ao pacote só os arquivos listados em `docs/runtime-inventory.json`.

```bash
PYTHONPATH=. python3 -B -m pytest -q
claude plugin validate .
```

O wrapper `python3 scripts/academic-research --help` lista as verificações mecânicas. O registro que ele mantém não certifica leitura, sentido nem qualidade científica. Detalhes de empacotamento em [docs/EMPACOTAMENTO.md](docs/EMPACOTAMENTO.md).

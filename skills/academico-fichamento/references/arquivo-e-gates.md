# Arquivo, gates e CLI do fichamento

Os comandos rodam pelo wrapper do plugin, de qualquer pasta:

```text
python <raiz-do-plugin>/scripts/academic-research <comando> ...
```

O módulo é `academic_research/fichamento.py`, só com a biblioteca padrão. A conversão local depende de `pdfinfo` e `pdftotext` no sistema.

## Onde o arquivo fica

Um `.md` por obra, com o nome do `id`, em `fichamentos/obras/` na raiz do artigo, salvo pasta própria do projeto. O Word sai em `fichamentos/obras/docx/`. Os fichamentos gravados no estudo ficam em `estudos/<study_id>/fichamentos/<note_id>.json`, e o `.md` aponta para eles pelo bloco `registro`.

## Formato

Um parágrafo por linha. O trecho numa linha que começa por `> `, com a chamada ao fim; em fonte de língua estrangeira, a linha `Tradução: ...` logo depois, separada por linha em branco; o comentário no parágrafo seguinte, separado por linha em branco; nenhum texto antes do primeiro trecho; `## Síntese` como único título, seguido da síntese final (três parágrafos são sugestão editorial).

```markdown
---
id: <sobrenome-ano-titulo-curto>
referencia: "<referência ABNT NBR 6023 completa, numa linha>"
titulo_curto: "<até 60 caracteres, para o nome do Word>"
fonte: <caminho do Markdown da obra, absoluto ou relativo a este arquivo>
acesso: full_text
idioma: <pt, es, en, it, de ou fr; opcional, detectado na fonte quando falta>
deslocamento_pagina: 0
recorte: "<parte da obra decidida pelo pesquisador; opcional>"
inicio_corpo: "<primeiras palavras do corpo, quando o sumário repete os títulos>"
tecnicos: <termos longos do autor, separados por vírgula; opcional>
secoes:
  - "<título literal da primeira parte>"
  - "<título literal da subseção numerada>"
ausencias:
  - "<título literal da parte sem trecho> | <motivo>"
  - "pp. <N>-<M> | <motivo>"
nao_titulos:
  - "<começo literal da linha numerada que é enumeração do autor> | <motivo>"
leitura_integral:
  fonte_sha256: <SHA-256 dos bytes da fonte lida>
  resultado: acrescimos
  conferido: "<o que a leitura em uma passada verificou>"
  acrescimos:
    - "<número do trecho> | <o que faltava ao raciocínio do autor>"
  ponderacoes_fora:
    - "<número do trecho> | <por que a continuação não muda o sentido, citando palavra dela>"
---

> <trecho literal> (SOBRENOME, ano, p. N)

<comentário: o passo do raciocínio do autor>

> <frase que atravessa a página> (SOBRENOME, ano, p. N-M)

Tradução: <só em fonte estrangeira: tradução fiel do trecho, sem chamada e sem aspas>

<comentário>

## Síntese

<parágrafo 1: problema e tese, cada frase com remissão [1] ou [1, 2]>

<parágrafo 2: desenvolvimento, método e achados, cada frase com remissão>

<parágrafo 3: conclusão e alcance, cada frase com remissão>
```

O frontmatter aceita um subconjunto de YAML com `chave: valor`, lista com `- item` sob a chave e um nível de subchaves. Valor com dois-pontos, barra vertical ou aspas vai entre aspas duplas.

- `secoes` usa o título como o autor o escreveu. O gate o procura na fonte na ordem declarada, preferindo a ocorrência em início de linha. Quando o sumário do texto repete os títulos antes do corpo, `inicio_corpo` indica onde o corpo começa.
- `deslocamento_pagina` soma à marca de página da fonte para chegar à página impressa. Markdown do corpus marca a página do PDF; a conversão local com `--page-offset` já grava a página impressa e usa `0`.
- `ausencias` aceita parte declarada e sem trecho (`título | motivo`) ou intervalo de páginas (`pp. N-M | motivo`). O motivo diz por que a parte ou as páginas não têm passo do raciocínio, como bibliografia, anexos ou lista de siglas. Página inteira dentro de parte ausente conta como justificada.
- `recorte` registra a decisão do pesquisador de fichar só parte da obra, em ao menos três palavras. As partes e páginas fora do recorte entram em `ausencias`, e a cobertura vale dentro do recorte. Não há mínimo editorial de trechos; o CLI apenas exige que a ficha não esteja vazia.
- `nao_titulos` só serve à linha numerada do corpo que é enumeração do autor e não título de parte. Não contam como título, e dispensam `nao_titulos`: linha numerada que termina em ponto, dois-pontos, ponto e vírgula ou vírgula; linha cheia que continua na linha seguinte, como a primeira linha de nota de rodapé, parágrafo numerado de acórdão ou dispositivo de norma; texto numerado que se repete três vezes ou mais, como cabeçalho corrido; linha em página ou parte registrada em `ausencias`.
- `idioma` escolhe a lista de ponderações do gate de leitura integral e decide se os trechos levam tradução: qualquer valor diferente de `pt` exige a linha `Tradução:`. Sem `idioma`, vale o detectado na fonte.
- `leitura_integral.fonte_sha256` liga a conferência aos bytes lidos, calculados com `shasum -a 256 <fonte>`. `acrescimos` usa o número do trecho no arquivo final. Com `resultado: sem_acrescimos`, a lista fica vazia e `conferido` diz o que foi lido.
- `registro` é escrito por `fichamento-register`. Não o edite à mão.

## Gates

```text
fichamento-check <ficha.md> [--fonte <fonte.md>] [--corpus <pasta das fontes>] [--gate g1,g2] [--json]
```

Exit 0 quando nenhum gate reprova; 1 com reprovação; 2 com arquivo ou fonte ilegível. Aviso não reprova, mas é lido.

| Gate | Reprova |
|---|---|
| `estrutura` | prosa antes do primeiro trecho, dois parágrafos depois de um trecho, título além de `## Síntese`, citação colada ao comentário |
| `acesso` | `acesso` diferente de `full_text`; ausência de hash de leitura correspondente e de seções do corpo localizadas fora do resumo; trecho tirado do bloco de resumo, abstract ou palavras-chave. Fonte curta exige conferência de procedência/completude, não reprova apenas pelo tamanho |
| `verbatim` | trecho que não casa com a fonte nas leituras autorizadas; caractere invisível no trecho; supressão dentro de palavra, com menos de seis palavras, maior que 220 caracteres ou que apaga só a negação; trecho que abre em minúscula ou fecha em preposição; chamada ausente; página da chamada diferente das páginas em que o trecho está (`p. N` numa página, `p. N-M` quando atravessa); ordem diferente da do texto; trecho sobreposto; comentário ausente ou maior que o trecho; nenhum trecho; `recorte` com menos de três palavras. Avisa comentário com número ou nome próprio ausente do trecho e presente na fonte fora dele, e supressão que omite negação |
| `traducao` | em fonte de idioma diferente de `pt`, trecho sem a linha `Tradução:` logo abaixo, ou com tradução vazia; linha `Tradução:` em ficha de fonte em português; tradução antes do primeiro trecho, depois do comentário, depois de `## Síntese` ou repetida; número da tradução ausente do trecho; nome próprio da tradução ausente do trecho e presente na referência ou na fonte fora do trecho. Avisa nome próprio da tradução sem correspondente visível no trecho. Tradução colada à citação, sem linha em branco, reprova em `estrutura` |
| `palavra-partida` | par de palavras que junto é palavra frequente no dicionário e separado tem pedaço raro, como `accountabi lity`, fora os pares com palavra funcional (`cuál es`) e as flexões de palavra frequente; `--corpus` aponta para a pasta com todas as fontes convertidas |
| `cobertura` | `secoes` vazio; seção não encontrada na ordem; seção sem trecho e sem ausência; ausência sem motivo ou para seção não declarada; trecho antes da primeira seção; item numerado do sumário da fonte (`Sumario:`, `Sumário:`, `Contents`) fora de `secoes`; título numerado do corpo fora de `secoes` e de `nao_titulos`; Avisa três ou mais páginas seguidas de corpo sem trecho, inclusive no começo e no fim, para avaliação semântica; não exige preencher páginas. Avisa título Markdown da fonte fora das seções |
| `leitura-integral` | bloco ausente; hash diferente da fonte; resultado inválido; `conferido` vazio ou sem descrição da conferência; acréscimo sem número válido, sem motivo ou com motivo que invoca a síntese; ponderação do autor nas duas frases seguintes ao trecho, ou concessão aberta pelo trecho, sem trecho que a cubra e sem registro em `ponderacoes_fora`; registro em `ponderacoes_fora` sem motivo específico ou sem vínculo com a continuação |
| `prosa` | clichê vetado; termos de teto acima do limite proporcional ao arquivo; inglês ou palavra sem acento na prosa própria; id de nó; emoji; ligação do trecho a outro trabalho ("nosso artigo", "defendemos", "nossa tese", "corrobora nossa hipótese"), inclusive entre aspas; avaliação do autor ("com razão", "acertadamente"), inclusive entre aspas; negação de contraste em série; régua de dois-pontos e travessões. Avisa trecho como sujeito do comentário |
| `clareza-final` | falta `## Síntese`; frase sem remissão final `[N]` ou `[N, M]`; remissão a trecho inexistente; número ausente dos trechos citados pela frase; palavra rebuscada da lista; abertura em substantivo abstrato. Avisa extensão, número de parágrafos, frases longas, nominalização densa, palavra longa e nome próprio sem trecho |

A prosa própria é o comentário e a síntese. A tradução não é prosa própria: não passa pelo verbatim, pela régua de prosa nem pela comparação de tamanho entre comentário e trecho. Termo entre asteriscos ou entre aspas fica fora das réguas de inglês e acento, porque é do autor.

### Leituras que o verbatim aceita

O trecho casa com a fonte inteira e na ordem em uma destas leituras: hífen de translineação juntado ou mantido, com o hífen suave seguido de quebra sempre juntado; texto cru; texto sem a chamada de nota colada à palavra, quando o número é nota existente na mesma página; corpo sem marca de página, cabeçalho corrido e notas de rodapé, que junta a frase que atravessa a página; e a leitura sem o espaço entre pedaços que o gate de palavra partida reconhece.

### Ponderação

A continuação do trecho são as duas frases seguintes do corpo, sem notas de rodapé nem cabeçalho corrido, até o começo do próximo trecho. O gate procura, pela língua da fonte, conectivos adversativos e concessivos em qualquer posição ("sin embargo", "sin perjuicio de que", "aunque", "contudo", "embora", "however", "though", "jedoch", "obwohl", "tuttavia", "sebbene", "toutefois", "bien que"), conectivos que só valem na abertura da frase ("pero", "mas", "but", "yet", "ma", "mais", "aber", "doch") e pares ("por un lado... por otro", "zwar... aber", "certes... mais"). "Pero, además", "Por otra parte", "Por outro lado" e "Yet another" não contam. A ponderação fica resolvida quando algum trecho a cobre.

A contagem de trechos não tem meta editorial. Não divida uma unidade citável para aumentar a contagem nem acrescente citações para silenciar avisos de intervalo. A cobertura de seções pode ser justificada por desenvolvimento redundante, indicando o trecho que já representa a ideia.

A comparação de extensão e a avaliação de importância, autonomia e redundância seguem a referência `revisao-de-ficha.md` e são documentadas no relatório. O CLI não certifica essas propriedades. As réguas de palavras e frases da síntese são exclusivas da prosa própria: não determinam a extensão das citações.

Gate verde não encerra a obra. A leitura do arquivo inteiro, como quem vai apresentar, vem depois, e qualquer edição volta aos gates.

## Word

```text
fichamento-docx <ficha.md> [-o <pasta>] [--cabecalho <cabecalho.json>] [--corpus <pasta>] [--substituir] [--ignorar-gates]
```

Roda os gates e recusa ficha com reprovação. Com `--ignorar-gates`, gera `Fichamento - <titulo_curto> - RASCUNHO.docx`, aberto por aviso de rascunho com o número de reprovações. Com gates verdes, gera `Fichamento - <titulo_curto>.docx`. A tradução sai logo abaixo do trecho, com recuo de 4 cm, Arial 10 e itálico, sem aspas e sem o rótulo. Sem dependência externa, sem as remissões da síntese e sem sobrescrever sem `--substituir`. O cabeçalho vem de `--cabecalho` ou de `cabecalho.json` na pasta do `.md`; sem ele, o documento abre na palavra FICHAMENTO.

## Registro

```text
fichamento-register --workspace <raiz> --study <study_id> --ficha <ficha.md> \
  [--source-id <fonte-...>] [--corpus <pasta>] [--substituir]
```

Roda todos os gates e recusa qualquer reprovação. Localiza a fonte do estudo pelos mesmos bytes de `fonte`, ou por `--source-id`, e recusa fonte sem `full_text`, sem `access.evidence` ou com bytes diferentes. Monta todos os fichamentos e confere cada passagem na cópia armazenada antes de gravar o primeiro. Cada trecho vira um `source-note` com `purpose: author_reconstruction`, descrito em [fontes e fichamentos](fontes-e-cli.md); trecho que atravessa página grava `page` como `N-M`; trecho traduzido grava a tradução em `reconstruction.translation`, e a passagem continua no original. Depois grava no `.md` o bloco `registro` com `study_id`, `source_id`, `source_sha256`, `conteudo_sha256` (hash de trechos, chamadas, traduções, comentários e síntese) e `note_ids`. Arquivo já registrado só é registrado de novo com `--substituir`; os `note_id` anteriores passam a `note_ids_anteriores` e os JSON antigos permanecem no estudo.

## Lote

```text
fichamento-batch --workspace <raiz> --study <study_id> [--fichas <pasta>] [--corpus <pasta>] [--output <relatorio.json>] [--json]
```

Lê `estudos/<study_id>/corpus/manifest.json` quando existe, na ordem dos itens; sem manifesto, agrupa as fontes registradas por `work_id`. Liga cada obra à ficha pelo `registro.source_id` ou pelo hash da fonte. Estados:

- `pendente_sem_texto_integral`, quando a obra só tem resumo ou excerto, a fonte `full_text` não tem evidência registrada, ou o item do corpus não tem Markdown cadastrado;
- `a_fichar`, quando há texto integral e nenhuma ficha;
- `ficha_reprovada`, quando a ficha existe e algum gate reprova;
- `ficha_sem_registro`, com gates verdes, mas os `note_id` não estão gravados ou não correspondem aos trechos;
- `ficha_alterada_apos_registro`, com gates verdes e registro completo, mas trechos, comentários ou síntese mudaram depois do registro (pelo `conteudo_sha256`, ou pelos comentários gravados quando o registro não tem esse hash);
- `fichada`, com gates verdes, um fichamento gravado por trecho e conteúdo igual ao registrado.

Para cada ficha, o relatório traz trechos, seções declaradas e com trecho, ausências e acréscimos da leitura integral. O arquivo de `--output` não é sobrescrito.

## Conversão local

```text
fichamento-convert --pdf <obra.pdf> --output <obra.md> [--page-offset <n>]
```

Extrai página por página com `pdftotext`, grava `<!-- page: N -->` antes de cada página com `N` igual à página do PDF somada a `--page-offset`, e registra no topo o hash do PDF e a versão do conversor. Lista as páginas sem texto, que pedem a rota com OCR do corpus. Não sobrescreve. Prefira a ingestão do corpus quando a obra estiver selecionada no estudo.

# Conferência por script e CLI

O módulo `academic_research/abnt_docx.py` usa somente a biblioteca padrão do Python. Invoque pelo wrapper central, de qualquer diretório:

```text
python <raiz-do-plugin>/scripts/academic-research abnt-build ...
python <raiz-do-plugin>/scripts/academic-research abnt-check ...
python <raiz-do-plugin>/scripts/academic-research abnt-extract ...
```

A forma equivalente a partir da raiz do plugin é `python -m academic_research.abnt_docx build|check|extract`. Nenhum comando sobrescreve arquivo existente. `--profile` aceita `enfam-rejub` (padrão), `enfam-coletanea` e `enfam-dissertacao`. `--profiles <arquivo.json>` troca o arquivo de perfis; o script recusa perfil com regra sem documento ENFAM e item na fonte, com NBR sem item ou com severidade fora de `erro` e `alerta`, e devolve código 2.

## Gerar o .docx

```text
abnt-build --input <versao-ativa.md> --output <pasta-nova>/trabalho.docx --profile <perfil>
```

Markdown aceito:

- `#` para o título; parágrafos antes do primeiro `##` como autoria e natureza.
- `## RESUMO`, `## ABSTRACT`, `## SUMÁRIO`, `## REFERÊNCIAS` e os demais títulos sem indicativo do perfil, centralizados e com o destaque das primárias.
- `## 1 INTRODUÇÃO`, `### 2.1 ...` e assim por diante como títulos numerados; o nível sai do indicativo.
- `>` para citação direta longa; `[^id]` e `[^id]: texto` para notas de rodapé; `**negrito**` e `*itálico*`.
- Cada parágrafo da seção de referências vira uma referência, com parágrafo vazio de espaço simples entre elas.

Ordem dos pré-textuais no Markdown: título, autoria, `## RESUMO` com palavras-chave, `## ABSTRACT` com keywords, `## SUMÁRIO` e só então `## 1 INTRODUÇÃO`.

O gerador aplica o perfil: A4, margens, Arial, entrelinha 1,5 no texto, no resumo e nas palavras-chave, recuo de parágrafo, destaque dos títulos, citação longa com recuo de 4 cm e espaço simples, referências à esquerda em espaço simples, notas reais do Word em espaço simples e paginação no cabeçalho à direita.

| Parâmetro | `enfam-rejub` e `enfam-coletanea` | `enfam-dissertacao` |
|---|---|---|
| Recuo de parágrafo | 1,5 cm | 2 cm |
| Citação longa | Arial 10 | Arial 11 |
| Notas | Arial 10 | Arial 10 |
| Paginação | Arial 10 | Arial 11 |
| Título do trabalho | Arial 12 | Arial 14 |
| Destaque dos títulos, da primária à quinária | maiúsculas e negrito; maiúsculas; negrito; negrito e itálico; itálico | maiúsculas e negrito; negrito; itálico; sem destaque; itálico |

O gerador não produz sumário automático, tabela, figura, lista, capa, folha de rosto, folha de aprovação nem ficha catalográfica. Na dissertação, esses elementos saem do modelo .docx da ENFAM. Listas e tabelas em Markdown saem como parágrafos e aparecem em `warnings`.

| Tipo | Significado | Conduta |
|---|---|---|
| `list_as_paragraph` | Lista Markdown convertida em parágrafo | Reescrever como alíneas (NBR 6024:2012, 4.2) ou texto corrido |
| `table_unsupported` | Tabela Markdown | Montar a tabela no Word (NBR 6022:2018, 6.7, no artigo; diretrizes, 3.8, na dissertação) |
| `markdown_link_literal` | `[texto](endereço)` sai literal no .docx | Trocar por texto e referência com `Disponível em:` |
| `footnote_definition_unused` | Nota definida sem chamada | Remover ou chamar a nota |

A saída JSON traz os hashes da entrada e do .docx e `text_fidelity`, que compara o texto normalizado do Markdown com o texto extraído do .docx, notas incluídas. Se não coincidirem, o código de saída é 2 e o arquivo gerado não deve ser usado. O gerador não corrige caixa de chamada, destaque de referência, ordem de referências nem palavra alguma.

## Conferir o .docx

```text
abnt-check --docx <trabalho.docx> --profile <perfil> --report <pasta>/conferencia.json [--quiet]
```

Códigos de saída: 0 sem achado de severidade `erro`; 1 com pelo menos um `erro`; 2 entrada inválida, perfil desconhecido ou inválido, ou relatório já existente. Alertas e indícios não mudam o código.

```json
{
  "schema_version": 2,
  "operation": "abnt-check",
  "profile": {"id": "enfam-rejub", "cadeia": ["enfam-rejub"], "criterios": ["..."], "ruleset_id": "enfam-formatacao", "ruleset_version": "3.0.0", "ruleset_sha256": "..."},
  "input": {"path": "...", "sha256": "...", "bytes": 0},
  "status": "com_erros | com_alertas | sem_achados",
  "summary": {"erro": 0, "alerta": 0, "ocorrencias_erro": 0, "ocorrencias_alerta": 0},
  "findings": [
    {
      "id": "abnt-001",
      "regra": "citacao_longa_recuo_4cm",
      "severidade": "erro",
      "fonte": {"documento": "Edital ENFAM 14/2026", "item": "2.3.1", "texto": "..."},
      "mensagem": "Recuo da citação longa diferente de 4 cm.",
      "local": {"parte": "document", "paragrafo": 14, "secao": "1 INTRODUÇÃO", "estilo": "Citação direta longa", "trecho": "..."},
      "esperado": "4.0 cm",
      "observado": "3.0 cm",
      "ocorrencias": 2,
      "locais": [{"paragrafo": 14}, {"paragrafo": 22}],
      "achados_relacionados": ["abnt-007"]
    },
    {
      "id": "abnt-002",
      "regra": "palavras_chave_minusculas",
      "severidade": "alerta",
      "indicio": true,
      "severidade_da_regra": "erro",
      "fonte": {"documento": "Edital ENFAM 14/2026", "item": "2.3.3.4", "norma": {"documento": "NBR 6028:2021", "item": "4.1.7"}, "texto": "..."}
    }
  ],
  "estimates": {"paginas": {"estimativa": 18, "paginas_word": null, "metodo": "..."}},
  "file": {"marcas_de_revisao": {"insercoes": 0, "exclusoes": 0, "comentarios": 0}},
  "references": [{"paragrafo": 120, "autores": ["AKUTSU", "GUIMARÃES"], "chave": "akutsu", "pessoa": true, "ano": "2015", "siglas": [], "trecho": "..."}],
  "citations": {"total_chamadas": 0, "chamadas": [{"autores": ["Akutsu", "Guimarães"], "anos": ["2015"], "forma": "parenthetical", "apud": null, "referencia": 120}]},
  "abstracts": {"RESUMO": {"palavras": 193, "paragrafos": 1, "palavras_chave": "..."}},
  "paragraph_roles": [{"paragrafo": 1, "papel": "title", "estilo": "...", "trecho": "..."}],
  "not_checked": ["..."],
  "sources_absent": ["..."],
  "limits": ["..."]
}
```

`fonte.documento` e `fonte.item` dão o documento ENFAM; `fonte.norma` dá a NBR remetida e, em `remissao`, a NBR intermediária quando a remissão passa por ela. Achados idênticos em locais diferentes são agrupados, e `locais` aparece quando há mais de uma ocorrência. Detalhe próprio de cada local, como `destaque_em` e `doi`, fica em `local` ou em `locais`. `achados_relacionados` liga achados da mesma causa, como a chamada com ano divergente e a referência de mesma autoria sem chamada. `paragrafo` é o índice do parágrafo no corpo do documento, o mesmo de `abnt-extract`. Marcas de revisão e comentários do arquivo aparecem contadas em `file`.

## Verificações

Cada verificação só roda quando a regra está no perfil.

Formato e texto:

- Página, margens e, na dissertação, cor preta (`pagina_a4`, `margens`, `cor_texto_preta`), com tolerância de 0,1 cm.
- Parágrafos do corpo, resumos e palavras-chave: tamanho, família, entrelinha 1,5 e recuo de primeira linha (`tamanho_texto_12`, `fonte_arial`, `entrelinha_texto`, `recuo_paragrafo`); na dissertação, alinhamento justificado (`alinhamento_justificado`). Entrelinha exata ou "pelo menos" é aceita quando equivale, com tolerância de 1 pt, a 1,5 vez o tamanho da letra (18 pt em corpo 12).
- Citação longa, reconhecida pelo recuo à esquerda ou pelo nome do estilo (Quote, Citação, Cita): recuo ausente ou desigual entre citações (`citacao_longa_recuo`), recuo diferente de 4 cm (`citacao_longa_recuo_4cm`), tamanho e família do perfil (`citacao_longa_fonte`), espaço simples (`citacao_longa_espaco_simples`), aspas envolventes e reticências sem colchetes.
- Citação curta com mais de três linhas estimadas e reticências sem colchetes (indícios).
- Notas: fonte menor nos artigos (`notas_fonte_menor`), Arial 10 na dissertação (`notas_tamanho`), espaço simples (`notas_espaco_simples`) e nota com chamada ou referência nos artigos (`notas_explicativas`, indício).
- Tamanho menor uniforme entre citações longas e notas nos artigos (`tamanho_menor_uniforme`).
- Paginação no cabeçalho ou rodapé na dissertação (`paginacao`); a posição vai para `not_checked`.

Estrutura e seções:

- Presença de resumo, abstract, sumário e referências conforme o perfil; resumo em outro idioma depois do resumo no idioma do documento; resumos antes da primeira seção; referências depois da última seção; pós-textuais na ordem do perfil (`resumo_presente`, `abstract_presente`, `sumario_presente`, `referencias_presente`, `ordem_elementos`). Na dissertação, sumário como último pré-textual (`sumario_posicao`).
- Indicativos: primeira seção 1 e sequência progressiva; título de seção sem indicativo no corpo (`numeracao_progressiva`); profundidade até a quinária (`secoes_ate_quinaria`); sinal entre indicativo e título (`indicativo_sem_sinal`); mais de um espaço, tabulação ou alinhamento fora da margem esquerda (`titulo_apos_indicativo`); seção sem texto antes do título seguinte (`secao_com_texto`); numeração iniciada na introdução (`introducao_numerada`).
- Numeração automática do Word (`w:numPr`) em título vai para `not_checked`, e o título seguinte não é cobrado como sucessor.
- Destaque dos títulos (`destaque_titulos_hierarquia`). Nos artigos: título sem destaque, destaques diferentes no mesmo nível e o mesmo destaque em níveis diferentes. Na dissertação: cada nível contra o mapa de 3.7, h.
- Títulos sem indicativo não centralizados e com destaque diferente do das primárias (`titulos_sem_indicativo_centralizados`, `titulos_sem_indicativo_destaque`). Na dissertação, o alinhamento de REFERÊNCIAS, APÊNDICES e ANEXOS não é conferido.
- Alíneas iniciadas por `a)`: ordem das letras, dois-pontos no texto anterior, minúscula inicial, ponto e vírgula e ponto final (`alineas`).

Resumo e palavras-chave:

- Parágrafo único sem enumeração (`resumo_paragrafo_unico`), número de palavras do perfil (`resumo_extensao`), marca de primeira pessoa (`resumo_terceira_pessoa`).
- Palavras-chave logo abaixo do resumo, expressão com dois-pontos, ponto e vírgula e ponto final (`palavras_chave`); quantidade do perfil (`palavras_chave_quantidade`); termo com inicial maiúscula (`palavras_chave_minusculas`, indício a confirmar contra substantivo próprio); na dissertação, expressão Palavras-chave ou Keywords em negrito (`palavras_chave_negrito`).

Referências:

- Espaço simples, alinhamento sem recuo, linha em branco entre entradas, ordem alfabética da entrada e dos elementos sob a mesma entrada, letras do ano na sequência da lista (`mesmo_autor_mesmo_ano`).
- Linha em branco entre referências: conta o parágrafo vazio ou o espaçamento entre parágrafos (depois da anterior somado a antes da seguinte) de pelo menos 10 pt.
- Destaque ausente e destaque não uniforme (erros); destaque fora do título do periódico ou do livro depois de `In:` (`referencias_destaque_local`, alerta). `local.destaque_em` diz onde vai o destaque naquela referência.
- Entrada fora de maiúsculas (indício), `Disponível em:` e `Acesso em:` para endereço eletrônico, mês abreviado, DOI sem acesso online declarado (indício) e DOI sem `https://doi.org/` (alerta, com `local.doi` na forma resolvível).
- Siglas da entidade, usadas para casar chamada e referência, saem só da entrada: a própria entrada quando é sigla, sigla entre parênteses na entrada e acrônimo da entrada.

Chamadas autor-data no corpo, nas citações longas e nas notas:

- Caixa das chamadas entre parênteses (`chamada_caixa`).
- Correspondência de sobrenome e ano com a lista, inclusive entidade por sigla. Quando falta a referência do ano citado e há referência da mesma autoria de outro ano sem chamada, os dois achados saem ligados em `achados_relacionados` (`chamada_sem_referencia`, `referencia_nao_citada`).
- Letras para mesma autoria e ano, datas em ordem cronológica, mesma autoria repetida em segmentos da mesma chamada com anos diferentes (`datas_mesma_autoria_reunidas`, indício, com a chamada reunida em `esperado`), uniformidade de et al., ordem alfabética recomendada no parêntese, citação de citação com a obra original listada (indício) e citação direta sem página ou localizador (indício).

Arquivo:

- Estimativa de páginas contra o limite do edital (`paginas_limite`, indício); quando o Word salvou o arquivo, também o valor de `docProps/app.xml`.

## Confirmação manual

A leitura de chamadas é heurística. Nome próprio no início de frase pode ser tomado como autor; sigla de entidade com mais de cinco letras citada em maiúsculas pode gerar falso erro de caixa; referência com estrutura atípica pode ter sobrenome ou ano mal extraído; o lugar do destaque só é inferido para artigo de periódico com volume ou número e para parte de obra com `In:`. Confirme no texto cada `chamada_sem_referencia`, `referencia_nao_citada`, `referencias_destaque_local` e cada achado com `indicio` antes de propor mudança.

Linhas e páginas são estimadas pela largura média do caractere, sem renderização. `not_checked` lista, por perfil, o que o relatório não cobre, como título em inglês, autoria em até cinco linhas e ORCID na ReJuB ou capa, folha de rosto e folha de aprovação na dissertação; esses itens vão para o roteiro manual.

## Extração para leitura manual

```text
abnt-extract --docx <trabalho.docx> --profile <perfil> --output <pasta>/leitura-docx.md
```

A extração lista cada parágrafo com `§` índice, papel atribuído, estilo e tamanho dominante, seguida das notas de rodapé. É a base da leitura manual e usa a mesma localização do relatório automático.

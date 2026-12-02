# Roteiro de leitura manual do trabalho formatado

Faça a primeira conferência completa por leitura integral. Depois de ajuste localizado, reaproveite essa evidência e confira o diff, trechos e dependências atingidos na versão nova. Registre claramente versão anterior, alcance reutilizado e verificações atuais. Mudança global de conteúdo ou composição amplia a leitura ou inspeção. Pedido explícito de normalização autoriza o lote mecânico abrangido; não exige novo aceite por ocorrência.

A leitura manual é a segunda camada da conferência e cobre o que exige julgamento. Ela parte do .docx conferido, pela extração de `abnt-extract`, e do relatório de `abnt-check` sobre o mesmo SHA-256. Se o hash divergir, reconcilie a mudança e atualize os relatórios sobre a versão atual, reaproveitando apenas verificações cujo conteúdo e dependências permaneçam válidos.

Aplique somente o perfil do relatório. Os itens abaixo indicam a fonte ENFAM e a NBR remetida; item de um perfil não se aplica a outro.

## Regra de atuação

Em pedido só de conferência, a IA lê, localiza e registra. Em pedido de normalização, aplica o lote mecânico abrangido e preserva o conteúdo. Cada item termina como achado, conformidade, falso positivo do script, item não examinado ou ponto que depende do pesquisador. Uma redação sugerida pode acompanhar o achado como proposta, identificada como proposta da IA; sua aplicação segue o contrato de `$academico-revisao`, com decisão, ordem e aplicação separadas.

Quando a verificação exigir a fonte original, como a página de uma citação direta, a data de publicação ou o tipo de documento, consulte o corpus e os fichamentos do estudo. Sem acesso à fonte, registre `nao_examinado` com o motivo; não presuma a informação nem a complete por memória.

## Ordem de leitura

1. Leia o relatório automático inteiro e separe erros, indícios e alertas por regra.
2. Leia o trabalho formatado do início ao fim na extração, com as notas.
3. Percorra a lista de referências entrada por entrada, com as chamadas correspondentes do relatório (`citations.chamadas`).
4. Volte a cada indício e a cada alerta do script e decida se é achado ou falso positivo, dizendo por quê.
5. Percorra `not_checked` item a item.

## Checklist

### 1. Tipo de documento e elementos essenciais de cada referência

A lista segue a NBR 6023:2025, remetida pelos editais (2.3.5.1, a) e pelas diretrizes de dissertação (2.3.1.1, k).

- Identifique o tipo pela fonte, não pela aparência da entrada: artigo de periódico (7.7.5 e 7.7.6), livro ou monografia (7.1 e 7.2), capítulo ou parte com `In:` (7.3 e 7.4), trabalho acadêmico (7.1.2), evento (7.8), legislação (7.11.1 e 7.11.2), jurisprudência (7.11.3 e 7.11.4), ato administrativo normativo (7.11.5 e 7.11.6), documento de acesso exclusivo em meio eletrônico (7.20). Na dissertação, compare também com os modelos de 2.3.1.3 das diretrizes.
- Confira os elementos essenciais do tipo e se os complementares adotados aparecem em todas as referências do mesmo tipo (6.8; diretrizes, 2.3.1.1, h).
- Documento consultado online: `Disponível em:` e `Acesso em:` ao final (6.6 e 8.13). Para artigo com DOI, confirme no registro do estudo se a consulta foi online.
- Legislação e atos estrangeiros ou supranacionais com jurisdição ou cabeçalho da entidade em maiúsculas, epígrafe e ementa conforme publicadas e dados do jornal oficial (7.11.1); órgão emissor subordinado precedido da jurisdição (8.1.2.2); homônimos com unidade geográfica (8.1.2.5); informações acrescidas no idioma do trabalho (6.5); casos omissos pelo código de catalogação vigente (6.9), com a solução registrada. Na dissertação, os casos omissos passam pelo bibliotecário da Enfam (diretrizes, 2.3.1.1, l).
- Versão consolidada, reformulação, retificação e alteração de ato normativo: confira se a referência identifica a versão efetivamente citada.
- Obra sem autoria: entrada pelo título, sem `Anônimo` (8.1.4), com artigo inicial e palavra seguinte em maiúsculas (8.2.1; diretrizes, 2.3.1.2.4).
- Somente obras citadas no texto (editais, 2.3.5.1, b; diretrizes, 2.3.1.1, j).

### 2. Abreviaturas

- Meses conforme o Anexo A da NBR 6023:2025, no idioma da publicação (8.6.2), inclusive em periódicos estrangeiros (`Nov.`, `Sept.`).
- Abreviaturas da lista de referências conforme o Anexo B da NBR 6023:2025 (6.10), por exemplo `ed.`, `org.`, `v.`, `n.`, `p.`, `[S. l.]`, `[s. n.]`; tipo de participação em minúsculas e no singular (8.1.1.4; diretrizes, 2.3.1.2.1, f).
- Abreviaturas nas chamadas conforme o Anexo A da NBR 10520:2023 (`p.`, `v.`, `t.`, `cap.`, `art.`, `inc.`, `local.`).
- Título de periódico abreviado só quando a abreviação consta da publicação (NBR 6023:2025, 8.2.6).
- Artigos: sigla na primeira menção entre parênteses, precedida do nome completo (NBR 6022:2018, 6.4, pelo edital, 2.3.2).

### 3. Nomes e padronização

- Último sobrenome de entrada (NBR 6023:2025, 8.1.1) e casos especiais: sobrenomes hispânicos, compostos, com grau de parentesco e com prefixos (8.1.1.3; diretrizes, 2.3.1.2.1, a a e).
- Diacríticos e grafia do nome como constam no documento; mesma pessoa com a mesma forma em todas as entradas (8.1.1).
- Nomes em escrita não latina ou transliterados: casos omissos pelo código de catalogação vigente (6.9). Registre a forma escolhida e sua fonte; sem fonte, deixe como ponto do pesquisador.
- Chamada no texto com a mesma forma de entrada da referência, em maiúsculas e minúsculas (NBR 10520:2023, 6.1.1, pelos editais, 2.3.4.2, a; diretrizes, 3.9.1, a), inclusive sobrenomes compostos e com partícula.
- Autores com mesmo sobrenome e ano: iniciais nas chamadas (NBR 10520:2023, 6.1.5; diretrizes, 3.9.1, f).

### 4. Citação de citação

- Citação de obra não lida no original leva `apud` e indica a fonte consultada com data e página (NBR 10520:2023, 7.3 e 8.1.3; diretrizes, 3.9.1, l).
- Somente a fonte consultada consta das referências (7.3). Se a obra original está listada, verifique no registro do estudo se ela foi lida; se foi, a chamada não é citação de citação.
- Afirmação atribuída a um autor só porque outro o menciona, sem `apud`, é achado.

### 5. Et al. e número de autores

- Nas chamadas, et al. só para quatro ou mais autores e de modo uniforme em todo o documento (NBR 10520:2023, 6.1.2; diretrizes, 3.9.1, b).
- Nas referências, até três autores todos indicados; quatro ou mais, convém indicar todos, permitido et al. (NBR 6023:2025, 8.1.1.1 e 8.1.1.2). Verifique a coerência entre a opção da lista e a das chamadas.

### 6. Páginas e localizadores

- Citação direta com página ou localização após a data (editais, 2.3.4.2, a; NBR 10520:2023, 6.1.3, 6.1.4 e 7.1.4; diretrizes, 3.9.1, h e m). Confira na fonte a página indicada.
- Volume, tomo ou seção antes da página; volume e número de periódico não entram na chamada (NBR 10520:2023, 7.1.3).
- Documentos não paginados: capítulo, artigo, inciso, localizador de e-book ou tempo de mídia como constam (7.1.4). Em norma jurídica, confira artigo, parágrafo e número na versão citada.
- Página eletrônica de artigo (e-location): mesma forma na chamada e na referência.
- Intervalo de páginas na referência de parte ou artigo (NBR 6023:2025, 7.7.5 e 8.7.2.4).

### 7. Forma das citações diretas

- Até três linhas entre aspas duplas; aspas simples para citação interna (NBR 10520:2023, 7.1; diretrizes, 3.9.1, k). Mais de três linhas em bloco (editais, 2.3.1; diretrizes, 3.4 e 3.5). Confirme visualmente as estimativas do script.
- Supressão `[...]`, interpolação `[ ]` e ponto final da frase (NBR 10520:2023, 5.2 e 7.1.2).
- `grifo nosso` quando houver destaque acrescentado e `tradução nossa` quando o trecho foi traduzido pelo autor (7.1.5 e 7.1.6). Texto oficial em português de ato estrangeiro não é tradução do autor.
- Transcrição literal: confira os trechos contra a fonte ou o fichamento; divergência de palavra é achado grave.

### 8. Resumo, abstract e texto

- Artigos: resumo informativo, com finalidades, metodologia, resultados e conclusões (editais, 2.3.3.4, no ReJuB; NBR 6028:2021, 2.6 e 4.1.3), em frases concisas e verbo na terceira pessoa (4.1.2 e 4.1.4), sem símbolos, contrações ou fórmulas fora de uso corrente (3.3).
- Dissertação: resumo com problema de pesquisa, objetivo, marco teórico, método e referência à linha de pesquisa (diretrizes, 2.1.7).
- Nenhum resultado, número ou afirmação no resumo que não esteja no corpo; nenhum limite declarado no texto que o resumo contradiga.
- Abstract equivalente ao resumo, sem acréscimo nem supressão de conteúdo.
- Palavras-chave representativas do conteúdo, preferentemente de vocabulário controlado (NBR 6028:2021, 2.1), equivalentes nas duas línguas; maiúscula inicial só em substantivo próprio ou nome científico (4.1.7), o que resolve cada indício `palavras_chave_minusculas`.
- Artigo ReJuB e Coletânea: introdução com delimitação, problema e objetivo geral, e considerações finais (2.3.4.1 e 2.3.4.3). Dissertação: introdução, desenvolvimento e conclusão pelos roteiros de 2.2.1 a 2.2.3 das diretrizes, com redação impessoal uniforme (2.2.2).

### 9. Estrutura, títulos e elementos do perfil

- Títulos do sumário idênticos aos do texto. Na dissertação, sumário sem pré-textuais e com a subordinação destacada como no texto (diretrizes, 2.1.13).
- Título em mais de uma linha alinhado sob a primeira letra da primeira palavra (NBR 6024:2012, 4.1, i; diretrizes, 3.7, j); alíneas e subalíneas com recuo e segunda linha sob a primeira letra do texto (NBR 6024:2012, 4.2, d e g; 4.3).
- ReJuB: título em português e em inglês, autoria com titulação, situação acadêmica e vínculos em até cinco linhas e ORCID após o nome (Edital 14/2026, 2.3.3.1 a 2.3.3.3). Coletânea: título e autoria em até cinco linhas (Edital 13/2026, 2.3.3.1 e 2.3.3.2). Em avaliação cega, verifique se o arquivo deve omitir a identificação.
- Artigos: notas só explicativas (editais, 2.3.4.2, b); nota de referência convertida em chamada autor-data é proposta, não correção. Autor com currículo sucinto, vinculação e endereço de contato (NBR 6022:2018, 5.1.2).
- Dissertação: capa, folha de rosto, ficha no verso, folha de aprovação, dedicatória, agradecimentos e epígrafe pelos itens 2.1.1 a 2.1.6 e pelos modelos do item 4 das diretrizes; primárias em página nova (3.7, i); paginação no canto superior direito, a partir da introdução (3.7, a e b); notas separadas por filete de 5 cm (3.9.2); destaques no texto em negrito e estrangeirismos em itálico (3.10).
- Ilustrações com palavra designativa, número, travessão, título, fonte e menção no texto; tabelas pelas normas tabulares do IBGE, com fonte (NBR 6022:2018, 6.6 e 6.7, nos artigos; diretrizes, 3.8, na dissertação).

### 10. Revisão dos achados do script

- Para cada `chamada_sem_referencia` e `referencia_nao_citada`, localize a chamada e a entrada; diga se é ausência real, divergência de ano ou forma, ou falso positivo de leitura.
- Para cada indício de estimativa (linhas, páginas), confira a forma renderizada quando houver visualizador; sem ele, mantenha como não examinado.
- Para `referencias_ordem_mesmo_autor` e `mesmo_autor_mesmo_ano`, proponha a ordem alfabética dos elementos sob a mesma entrada (NBR 6023:2025, 9.1) e as letras do ano na sequência da lista, ajustando as chamadas (NBR 10520:2023, 6.1.6; diretrizes, 3.9.1, g).
- Para `referencias_destaque_ausente` e `referencias_destaque_local`, proponha o destaque no lugar indicado em `local.destaque_em`, uniforme em toda a lista (NBR 6023:2025, 6.7; diretrizes, 2.3.1.1, g).
- Para `referencias_doi_sem_acesso`, confirme no registro do estudo se a consulta foi online; se foi, proponha `DOI: https://doi.org/...` seguido de `Disponível em:` e `Acesso em:` (NBR 6023:2025, 6.6 e 7.7.6).
- Para `datas_mesma_autoria_reunidas`, proponha a chamada de `esperado` (NBR 10520:2023, 6.1.7; diretrizes, 3.9.1, i). Quando cada segmento tiver artigo ou página próprios, leve ao pesquisador as duas formas, a reunida e a que conserva os localizadores.

## Relatório da leitura

Grave um JSON novo, sem sobrescrever arquivo existente, e mostre ao pesquisador um resumo legível.

```json
{
  "schema_version": 1,
  "operation": "abnt-manual-reading",
  "observed_at": "2026-09-16T00:00:00+00:00",
  "actor": "assistente",
  "origin": "model_proposal",
  "docx": {"path": "...", "sha256": "..."},
  "check_report": {"path": "...", "sha256": "..."},
  "profile": "enfam-rejub",
  "items": [
    {
      "item_id": "leitura-001",
      "checklist": "1. Tipo de documento e elementos essenciais",
      "status": "achado",
      "local": {"paragrafo": 131, "nota": null, "trecho": "UNIÃO EUROPEIA. Versão consolidada do Tratado..."},
      "fonte": {"documento": "Edital ENFAM 14/2026", "item": "2.3.5.1, a", "norma": {"documento": "NBR 6023:2025", "item": "7.11.1"}},
      "observacao": "Descrição objetiva do que foi visto e por que diverge da regra.",
      "evidencia": "Fichamento, página da fonte ou trecho do relatório automático que sustenta a observação.",
      "script_finding_ids": ["abnt-028"],
      "proposta": {"texto": "Redação sugerida, se houver", "natureza": "proposta_da_ia"},
      "depende_do_pesquisador": false,
      "alteracao_aplicada": false
    }
  ],
  "script_findings_reviewed": [
    {"finding_id": "abnt-042", "resultado": "confirmado", "razao": "..."},
    {"finding_id": "abnt-001", "resultado": "falso_positivo", "razao": "..."}
  ],
  "not_examined": [{"item": "...", "motivo": "fonte original fora do corpus"}],
  "pending_for_researcher": ["..."],
  "limits": ["Leitura sobre a extração textual; sem renderização visual do .docx."]
}
```

`status` usa `achado`, `conforme`, `falso_positivo_do_script`, `nao_examinado` ou `depende_do_pesquisador`. `alteracao_aplicada` é sempre `false` neste relatório; a aplicação, quando ordenada, fica registrada pela revisão, e a nova versão recebe conferência proporcional às mudanças, mantendo a evidência integral anterior e seus limites.

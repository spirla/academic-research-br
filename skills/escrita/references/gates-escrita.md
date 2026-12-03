# Contrato dos gates de escrita

A fonte canônica executável é `references/gates-escrita-v2.4.json`, versão 2.4.0. O arquivo declara versão, hash dos insumos lidos, limites linguísticos e doze dimensões para cada regra: finalidade, classe, escopo, idioma, severidade, etapa, verificação, contextos protegidos, exceções, fundamento, exemplo problemático e contraexemplo legítimo. Não copie as regras para outro cadastro. Este documento explica como consumi-las.

O runtime não lê o vault. Os caminhos de proveniência no JSON são lógicos e os
hashes identificam os conteúdos efetivamente examinados. Para atualizar, refine
primeiro o guia curado autorizado, confira o diff e o novo hash, gere uma nova
versão do JSON e só então mude a versão referida pela skill. Não altere a versão
publicada no lugar nem mantenha duas versões como vigentes.

A régua de leitura [prosa-academica.md](prosa-academica.md) entra na
proveniência do conjunto pelo SHA-256 dos seus bytes, na fonte
`academico-prosa-academica`. Editar a régua exige gerar nova versão do JSON com
o novo hash; a suíte de testes recusa o conjunto vigente cujo hash registrado
não confira com o arquivo.

## Versões preservadas

A versão 1.0.2 permanece em `references/gates-escrita-v1.json` e a 2.0.0 em
`references/gates-escrita-v2.json`, ambas como registro histórico, sem edição e
sem uso pelo runtime. A 2.1.0 registra os hashes das duas como
`superseded_ruleset`.

A 2.0.0 conservou as nove regras da 1.0.2 e acrescentou quatro construções
proibidas derivadas da skill de prosa jurídica do gabinete e adaptadas ao
artigo: `PROIBIDO-PT-METADISCURSO`, `PROIBIDO-PT-META-PESQUISA`,
`PROIBIDO-PT-DISCURSO-INTERNO` e `PROIBIDO-PT-JARGAO-ENGENHARIA`. Como o guia de
clichês do vault virou ponteiro em 15/09/2026, a proveniência registra os
arquivos daquela skill pelo caminho lógico e pelo hash lidos em 16/09/2026.

A 2.1.0 aplica a revisão independente da régua decidida pelo pesquisador em
16/09/2026. Ela conserva os identificadores das treze regras da 2.0.0, amplia os
detectores das construções proibidas, abre a exceção delimitada de problema e
objetivos na parte metodológica, acrescenta quatro adjetivos à ênfase vazia e
cria sete alertas: `ALERTA-PT-CONECTOR-EMPOLADO`, `ALERTA-PT-MOLDURA-MARKETING`,
`ALERTA-PT-SUBSTANTIVO-DECORATIVO`, `ALERTA-PT-PERIODO-LONGO`,
`ALERTA-PT-ENUMERACAO-AMBIGUA`, `ALERTA-PT-CADEIA` e `ALERTA-PT-CACOETE`. O
relatório ganha o estado `assessment_required` e a contagem
`unassessed_prohibited`. A entrada não mudou, e o incremento é de versão menor.

A versão 2.2.0 preserva as regras executáveis da 2.1.0 e atualiza a proveniência da régua aprovada em 21/09/2026: paráfrase com literal no dossiê e ressalvas materiais junto às afirmações. A 2.1.0 permanece sem edição como histórico, com hash registrado na versão nova.

A versão 2.3.0, de 28/09/2026, preserva as mesmas regras executáveis e registra o novo hash da régua depois do acréscimo sobre prosa por problemas e proposições, seleção de citações diretas e método descrito pelos procedimentos realizados. A 2.2.0 permanece sem edição como histórico, com hash registrado na versão nova.

A versão 2.4.0 tem as mesmas regras executáveis e registra o hash da régua que guarda só a regra do gênero acadêmico. A 2.3.0 permanece em `references/gates-escrita-v2.3.json`, sem edição e sem uso pelo runtime, com hash registrado na 2.4.0.

## Aplicação

Execute, a partir da raiz do plugin:

```text
python3 -m academic_research.gates evaluate \
  --input <entrada.json> [--report <parecer.json>]
```

A entrada contém exatamente:

```json
{
  "schema_version": 1,
  "operation": "draft",
  "language": "pt-BR",
  "text": "texto examinado",
  "previous_text": null,
  "protected_spans": [],
  "contextual_assessments": []
}
```

`operation` aceita `draft`, `edit`, `translate`, `review` e `final_check`;
`language`, `pt-BR` ou `en`. Em edição e tradução, `previous_text` permite
comparar alcance. Cada contexto protegido informa `start`, `end`, `kind` e
`label`; os tipos são `quotation`, `citation`, `source_title` e
`technical_term`. Os deslocamentos se referem ao texto UTF-8 já decodificado em
string Python, com início inclusivo e fim exclusivo.

Avaliação contextual é decisão fundamentada da skill, não resultado da busca
lexical. Cada item informa `rule_id`, `status`, `excerpt`, `start`, `end`,
`text_version`, `reason` e `suggestion`. `text_version` aceita `current` ou
`previous`; os deslocamentos têm a mesma convenção dos contextos protegidos, e
o intervalo deve reproduzir exatamente `excerpt` na versão indicada. Os estados
são `confirmed`, `false_positive`, `requires_human_choice` e `meaning_change`.
A regra precisa ser aplicável ao idioma e à operação da entrada. A mesma regra e
localização não recebem dois julgamentos no mesmo pedido.

Uma dispensa resolve apenas a ocorrência localizada na versão indicada, com o
mesmo `start` e `end` do candidato. Uma avaliação sobre `previous` não elimina
candidato em `current` e não pode trazer sugestão de correção para a versão
atual. Na versão corrente, se o intervalo avaliado cruzar citação, título,
referência ou termo técnico protegido para a regra, o relatório conserva e
sinaliza o trecho, omite a sugestão e não o transforma em correção. Não registre
escolha humana que não ocorreu. Uma correção que mude tese, método, resultado,
conclusão ou alcance fica como proposta não aplicada no contrato da unidade de
escrita.

## Construções proibidas e avaliação obrigatória

As regras de classe `prohibited_construction` têm severidade
`block_if_confirmed`. A ocorrência lexical ou de padrão vira candidato e pede
leitura. Avaliada como `confirmed`, recebe `blocking` e `block_delivery`, e o
relatório fica `blocked`. Avaliada como `false_positive`, exige razão
localizada, como trecho da seção de método, frase de problema ou de objetivo
exigida pelo destino na parte metodológica, termo técnico que é objeto do artigo
ou remissão que nomeia tabela. Avaliada como `requires_human_choice` ou
`meaning_change`, conta como avaliada, recebe `human_choice_required` e deixa o
relatório em `review_required` até a escolha do pesquisador ser registrada numa
nova avaliação. Em contexto protegido, prevalece `protected_conflict`.

Na conferência final (`final_check`), todo candidato dessas regras precisa de
avaliação registrada. O candidato sem avaliação recebe `assessment_required` e
`block_delivery_until_assessed`, soma em `counts.unassessed_prohibited` e leva o
relatório a `delivery_status: assessment_required`, com código de saída 2.
Havendo também confirmação, prevalece `blocked`. Em `review`, o candidato sem
avaliação continua `contextual_candidate`, recebe a consequência
`impediment_to_resolve_in_authorized_application` e também soma em
`unassessed_prohibited`, mas o relatório fica `review_required` e o parecer é
emitido. Em `draft`, `edit` e `translate`, o candidato é triagem e só pede
leitura.

Essas quatro regras cobrem a parte localizável. O critério de leitura de cada regra está na tabela de `## Relação com os gates` da [régua da prosa acadêmica](prosa-academica.md). O defeito que o gate não localiza fica com a leitura da régua e com a [fase final de prosa](../../../references/fase-final-de-prosa.md).

Se a fase final de prosa alterar o texto depois da conferência, repita `final_check` na versão resultante. O relatório que acompanha a entrega é o dessa versão.

## Citação de fonte

O gate não confere se a fonte sustenta a frase, mas a skill aplica a regra de
citação da régua antes de avaliar os candidatos de meta-pesquisa. Resumo não
sustenta citação nem afirmação atribuída; serve só à triagem e ao contexto. A
afirmação atribuída a autor exige passagem literal do texto integral, com
localizador, e a paráfrase exige atribuição e localizador na prosa e passagem literal conferida no dossiê; não é obrigatória a transcrição no manuscrito. A fonte sem texto integral lido não sustenta afirmação e fica
em `pending_citations`, pelo contrato de `escrita-e-cli.md`. Um candidato como
"examinadas pelos resumos" não se dispensa com a razão de que o resumo foi
citado.

## Alertas de leitura

Alertas contextuais têm severidade `warn` e não bloqueiam sozinhos, em nenhuma operação. O critério de leitura de cada alerta está na tabela da régua. `notável`, `verdadeiro` e `genuíno` ficaram fora da ênfase vazia porque têm uso jurídico consolidado (notável saber jurídico, documento verdadeiro, assinatura genuína) e gerariam ruído na prosa jurídica; `rico`, `profundo`, `fascinante` e `poderoso` entraram.

`ALERTA-PT-PERIODO-LONGO` usa o matcher `sentence_length`. Ele marca o período com mais de `max_words` palavras (40), sem contar palavras em contexto protegido, em passagem entre aspas duplas e em parêntese com ano. `ALERTA-PT-CACOETE` usa o matcher `frequency` e marca as ocorrências de cada grupo que passam de `max_per_window` a cada `per_words` palavras do texto (uma a cada duas mil). `ALERTA-PT-ENUMERACAO-AMBIGUA` e `ALERTA-PT-CADEIA` usam padrões. Essas métricas e padrões só localizam candidatos; o carregamento do conjunto recusa regra métrica com severidade de bloqueio.

O matcher `word_list` aceita, além de `values`, uma lista opcional `patterns` de
expressões regulares. `PROIBIDO-PT-DISCURSO-INTERNO` a usa para localizar "o
modelo" e "a IA" como agente da escrita sem marcar "o modelo europeu de
cooperação".

## Códigos de saída e contextos protegidos

O código de saída 2 significa veto mecânico não protegido, construção proibida
confirmada fora de contexto protegido, candidato proibido sem avaliação na
conferência final ou erro de contrato; o JSON distingue os casos.

Um veto encontrado em citação literal, título de fonte ou termo técnico
protegido não é apagado: o relatório usa `protected_conflict`, conserva o hash
do texto e pede sinalização. Os vetos `crucial`, `em conclusão` e `em síntese`
valem para prosa própria em português; não foi criada uma lista inglesa por
tradução mecânica.

O relatório registra a versão e o SHA-256 do conjunto, hashes das versões do
texto, achados, versão textual, localização, fundamento, consequência e limites.
`text_unchanged: true` descreve a ação do auxiliar: ele só avalia. Em `review` e
`final_check`, como nas demais operações, nenhuma sugestão é aplicada pelo
runtime. A skill continua responsável pelo exame de sentido, e o pesquisador
pelas escolhas substantivas.

## Exportação rastreável

```text
python3 -m academic_research.gates export \
  --output <gates-escrita-v2.4.json>
```

A exportação copia os bytes da fonte canônica e devolve o hash. O destino deve
ser novo para não sobrescrever prova anterior. O auxiliar grava primeiro em um
temporário próprio e só publica por vínculo exclusivo depois da escrita
completa. Se a escrita falhar, remove apenas esse temporário; uma saída
preexistente permanece intacta e continua recusada. O export não contém caminho
pessoal e não consulta o vault em runtime.

## Limites

Correspondência lexical localiza ocorrências ou candidatos. O runtime não usa
esse resultado para inferir autoria ou originalidade. O JSON não autentica
pessoa, decisão ou qualidade científica. Frequência não decide se repetição
técnica é necessária. A revisão em inglês exige julgamento próprio do idioma; a
versão 2 mantém essa lacuna em vez de transportar proibições de português.

No caso preservado do ticket 09, `não permitem atribuir causalidade` virou
`impede atribuí-la causalmente`, e a tradução usou `rules out attributing ...
causally`. O contexto ainda limitava a inferência, mas as novas frases podem
sugerir impossibilidade. A formulação precisa em português é: `Com estes dados,
os relatos não são suficientes para atribuir causalidade ao uso da ferramenta.`
Em inglês: `With these data, the reports are not sufficient to attribute the
improvement causally to use of the tool.` O gate sinaliza a comparação; não
altera retrospectivamente a prova do ticket 09. Esse par causal é uma
salvaguarda delimitada do caso observado: não promete localizar toda mudança de
sentido.

# Contrato de fontes e fichamentos locais

Execute o módulo a partir da raiz do plugin com o Python do ambiente do projeto:

```text
python3 -m academic_research.sources <comando> ...
```

Os mesmos comandos estão no wrapper `scripts/academic-research`.

## Preservar uma fonte

```text
source-add --workspace <diretório> --study <id> --file <arquivo> \
  --work-id <identidade-local-da-obra> --title <título> --language <idioma> \
  --access <full_text|abstract|excerpt> \
  [--variant <original|version|translation> --related-source <source_id>]
```

`work_id` é uma identidade local explícita, e DOI ou outro identificador bibliográfico nunca é presumido. Repetir a mesma entrada devolve o objeto existente. Conteúdo idêntico com outro `work_id` não é fundido. Versões e traduções exigem uma fonte relacionada da mesma obra.

## Evidência de texto integral

`--access full_text` só é aceito com evidência observável, gravada em `access.evidence`:

- `corpus_pdf_markdown`, quando o Markdown vem da ingestão do corpus, ligado ao PDF preservado e ao perfil de conversão, sem página vazia depois da conversão;
- `observed_extent`, quando o próprio arquivo tem ao menos 1.000 palavras e 3 páginas marcadas com `<!-- page: N -->` ou `<!-- pdf-page: N -->`.

Sem uma delas, o comando recusa e pede `abstract` ou `excerpt`. Também recusa `full_text` para bytes já registrados no estudo como `abstract` ou `excerpt`. Fonte registrada como `full_text` antes dessa exigência continua legível, mas não sustenta fichamento de reconstrução nem afirmação na escrita; repetir `source-add` com os mesmos argumentos confere a extensão e grava a evidência no registro existente, e a saída traz `evidence_added: true`.

O original fica em `<workspace>/estudos/<study_id>/fontes/<source_id>/`, acompanhado por `metadata.json`. O metadado registra SHA-256, formato, idioma, extensão observada, bytes, caracteres, linhas e limites de OCR, tabelas e paginação. O hash identifica os bytes preservados; não certifica identidade bibliográfica nem conteúdo.

Formatos aceitos: `.txt`, `.md` e `.markdown`, todos em UTF-8. O módulo não converte outros formatos. Uma falha ocorre antes da criação do objeto de fonte.

## Registrar o fichamento

Prepare um JSON UTF-8 e invoque:

```text
source-note --workspace <diretório> --study <id> --note-file <fichamento.json>
```

Contrato exato da entrada:

```json
{
  "source_id": "fonte-...",
  "source_sha256": "hash devolvido por source-add",
  "claim": "afirmação examinada",
  "support": "direct | partial | contextual | contrary | not_checked",
  "passage": {
    "text": "trecho literal",
    "start_line": 1,
    "end_line": 1
  },
  "source_position": "o que a fonte sustenta nessa passagem",
  "interpretation": "leitura proposta da passagem",
  "hypothesis": null,
  "assessment": {
    "relevance": {"status": "examined | not_examined", "text": "fundamento"},
    "method": {"status": "examined | not_examined", "text": "fundamento"},
    "limitations": {"status": "examined | not_examined", "text": "fundamento"},
    "quality_status": "provisional | assessed"
  }
}
```

`passage` pode ser `null` somente com `support: "not_checked"`. Quando presente, o texto literal deve ocorrer entre as linhas indicadas na cópia armazenada. O auxiliar acrescenta `locator_status: "verified_against_ingested_text"`; isso confere só o localizador.

O registro acrescenta `field_origins`: a passagem é marcada como `source_literal`; posição da fonte, interpretação e avaliação como `model_derived`; hipótese como `model_proposal`. Essas marcas descrevem o fluxo do fichamento e não autenticam autoria ou compreensão.

Use `quality_status: "provisional"` quando o acesso for `abstract` ou `excerpt`. Esse fichamento serve à triagem e fica fora do apoio na escrita. Os campos de avaliação registram o julgamento produzido durante a leitura. O código confere apenas estrutura, identidade, hash, vínculo ao estudo, estado e localizador; não produz nem certifica o julgamento acadêmico.

Cada fichamento fica em `<workspace>/estudos/<study_id>/fichamentos/<note_id>.json`. `source_reference.stored_relative_path` permite retornar à cópia exata, e `source_sha256` impede ligar silenciosamente o fichamento a outros bytes.

## Propósito do fichamento

O contrato acima é o do fichamento de exame de afirmação: `claim` é a afirmação examinada e `support` diz quanto a passagem a sustenta. Entrada sem `purpose` continua nesse regime e gera o registro de sempre, sem campo novo.

O fichamento de reconstrução, produzido por `fichamento-register` a partir do arquivo da obra, declara o propósito e acrescenta o bloco `reconstruction`:

```json
{
  "purpose": "author_reconstruction",
  "reconstruction": {
    "document_id": "id do arquivo de fichamento da obra",
    "sequence": 7,
    "section": "título literal da parte do texto",
    "page": "217",
    "added_in_full_reading": false,
    "translation": "tradução do trecho, só em fonte de língua estrangeira"
  },
  "claim": "passo do raciocínio do autor, igual ao comentário do trecho",
  "support": "direct",
  "source_position": "passo do raciocínio do autor, igual ao comentário do trecho",
  "interpretation": "sem interpretação própria",
  "hypothesis": null,
  "assessment": {"relevance": {"status": "not_examined", "text": "..."}, "...": "..."}
}
```

Os demais campos seguem o contrato. O auxiliar recusa o fichamento de reconstrução quando a fonte não está registrada como `full_text` com `access.evidence`, quando falta a passagem ou o apoio não é `direct`, quando há hipótese e quando a pertinência aparece como examinada. `page` é texto ou `null`, com `N-M` para trecho que atravessa página; `added_in_full_reading` marca o trecho acrescentado na leitura integral. `translation` é opcional, texto não vazio, e guarda a tradução do trecho de fonte estrangeira; `passage` continua literal no original. `purpose: "claim_examination"` explícito não aceita `reconstruction`.

No registro, `purpose` e `reconstruction` são gravados, `field_origins` ganha `claim` e `reconstruction` como `model_derived`, e o aviso diz que o apoio `direct` qualifica só a atribuição do passo ao autor. O vínculo não transforma o passo do autor em apoio a afirmação de outro trabalho. O argumento que usar o trecho julga esse apoio e, quando a afirmação do artigo vai além do autor, registra fichamento de exame de afirmação sobre a mesma passagem.

`schema_version` continua 1. Os consumidores de fichamento (argumento, escrita, discussão e auditoria) leem os dois propósitos pelos mesmos campos.

## Uso na escrita

A escrita recusa, em `evidence_uses`, fichamento cuja fonte não seja `full_text` ou não tenha `access.evidence`, qualquer que seja o apoio registrado. A mensagem diz qual das duas faltou. Resumo e excerto servem à triagem e ao contexto de quem escreve; a necessidade de ler o texto integral fica em `pending_citations`.

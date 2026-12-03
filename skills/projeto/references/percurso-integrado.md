# Coordenação do percurso integrado

O percurso integrado completo aplica-se quando esse produto foi pedido. Uma entrega delimitada usa somente etapas pertinentes e, se precisar de relatório da CLI, `scope: point`. Não se inventam etapas, dispensas humanas ou roast para satisfazer `scope: integrated`.

Use os comandos especializados pelo wrapper central e preserve seus artefatos canônicos. O coordenador não pesquisa, converte, ficha, analisa, escreve ou revisa: ele confere um manifesto produzido depois da execução e apresenta um relatório legível.

## Ordem bibliográfica e corpus

1. Configure as bases pertinentes ao estudo e execute estratégias reais em português e inglês quando houver capacidade. Cada base registra tentativa, resultado, falha ou pendência.
2. Reconcilie ocorrências, compare pertinência, relevância e impacto contextualizado e congele somente as obras selecionadas e suas versões.
3. Adquira e ingira as sementes quando o PDF for necessário para ler as referências. Preserve obra, versão, hash, URL solicitada, URL final e referência oficial em campos distintos.
4. Valide o manifesto canônico do snowball e percorra exatamente uma camada. Somente `selected_works` pode alimentar o corpus. Itens descobertos e complementos não viram sementes.
5. Contraste depois com Consensus. Coincidência é cruzamento de descoberta, não confirmação científica independente. Indisponibilidade do serviço permanece explícita.
6. Adquira e ingira os complementos incorporados sem reabrir o crawl. Preserve prioridade, função, razão e referências de evidência recebidas da seleção.
7. Só declare o corpus completo quando todas as fontes selecionadas tiverem PDF e Markdown; caso contrário, mantenha a pendência de cada item.

Use o registro de fontes existente para ligar Markdown, passagem e fichamento. Não crie um segundo cadastro nem outro conversor. Com o corpus formado, fiche a base pela skill de fichamento: `fichamento-batch` lê o manifesto e lista cada obra como fichada, a fichar ou pendente sem texto integral; cada obra passa sozinha pelo fluxo até `fichamento-register`, que grava um fichamento de reconstrução por trecho. Confirme passagens relevantes no PDF, especialmente após OCR ou quando houver tabelas, fórmulas e figuras.

## Escrita, revisão e auditoria

Ligue fonte e versão ao fichamento, afirmação e unidade de escrita por IDs e hashes dos registros especializados. Esse vínculo comprova identidade e integridade do percurso, não apoio semântico. Registre análise quantitativa ou qualitativa quando pertinente; em sua ausência, registre a razão da dispensa.

Execute os gates de revisão e conferência final com o mesmo ID, versão e hash do conjunto de regras. A [fase final de prosa](../../../references/fase-final-de-prosa.md) roda na skill que entrega o texto, antes da conferência final da versão destinada à entrega. O roast real é independente e somente leitura. Registre o parecer antes da decisão e mantenha separados o que foi aceito, o que foi autorizado e o que foi aplicado. A auditoria deve observar a versão realmente destinada à entrega e incluir as operações registradas de escrita e análise na preparação da declaração de uso de IA.

## Relatório e retomada

Em estudo gerenciado, use uma única raiz persistente para o artigo, fora do vault conforme o núcleo acadêmico: inicialize o Git local nessa pasta, abra o workspace e mantenha nela corpus, fontes, fichamentos, argumentos, análise, escrita e o estado necessário à continuidade. Prepare essa mesma raiz com `repository-prepare`; não crie um repositório paralelo só para o manuscrito. O vault recebe as versões de consulta e o conhecimento curado, sem os diretórios de execução.

Após o percurso, prepare um manifesto de coordenação com `schema_version`, `study_id`, `scope`, etapas ordenadas, trilha especializada, escolhas, observações de modelos e serviços, pendências e limites. Cada artefato leva caminho relativo e SHA-256. Cada item da trilha aponta por `id_path` ao ID real do registro e, quando houver identidade de estudo, por `study_id_path` ao mesmo estudo. `refers_to` só aponta para itens anteriores e cada vínculo tem uma conferência no JSON especializado.

Use:

```text
python <raiz-do-plugin>/scripts/academic-research project-report \
  --manifest <manifesto-integrado.json> \
  --output <relatorio-novo.md>
```

O comando rejeita hash, identidade, estudo ou vínculo divergente e nunca sobrescreve manifesto, insumo ou relatório preexistente. Em `scope: point`, informe somente as etapas executadas ou justificadamente dispensadas; gates e trilha completa só são exigidos quando pertinentes. Em `scope: integrated`, todas as etapas e a trilha fonte→fichamento→afirmação→escrita→roast→decisão→autorização→versão→auditoria são obrigatórias.

No encerramento, conserve no projeto o estado canônico necessário para reencontrar decisões, propostas não autorizadas, alterações aplicadas e pendências. Consulte `repository-resume`, `revision-resume` e `audit-resume` quando a retomada precisar deles; suas saídas regeneráveis não exigem cópias permanentes. A síntese derivada não substitui manifestação humana. Limpe os temporários da execução e publique somente as entregas abrangidas pelo pedido. Uma evidência nova reabre apenas seus dependentes fundamentados.

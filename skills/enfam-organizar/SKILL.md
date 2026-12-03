---
name: enfam-organizar
description: Entra no ambiente virtual da ENFAM com a sessão do aluno e organiza o material de todas as disciplinas disponíveis para ele — planos, slides, textos e tarefas — em uma pasta por matéria, com guia da disciplina, baixando também os arquivos citados no plano de aulas quando houver acesso. Use quando o pesquisador pedir para organizar, baixar ou atualizar o material do mestrado ou de uma disciplina da ENFAM.
---

# Organizar o material da ENFAM

Aplique o [núcleo acadêmico](../../references/nucleo-academico.md). O produto é uma pasta por disciplina no segundo cérebro acadêmico do pesquisador, completa o bastante para ele estudar sem voltar ao ambiente virtual.

## Entrar

O ambiente virtual é o Moodle da ENFAM, em `https://ead.enfam.jus.br`. Conduza o acesso; o pesquisador só digita a própria senha.

1. Abra `https://ead.enfam.jus.br/my/courses.php` no navegador que o ambiente oferecer, de preferência o do pesquisador, onde a sessão pode já estar aberta.
2. Confira quem está na sessão pelo menu do usuário, no mesmo navegador em que você vai trabalhar. "Visitante", ou a lista de cursos vazia, significa que ninguém entrou ali; sessão aberta em outro navegador não vale.
3. Sem sessão, abra `https://ead.enfam.jus.br/login/index.php`, diga ao pesquisador em que janela ou painel a página está e peça que ele entre ali e avise. Não digite senha nem código, nem os peça no chat.
4. Quando ele avisar, recarregue a lista de cursos e confirme o nome dele e as disciplinas antes de seguir. Se a sessão cair no meio do trabalho, volte ao passo 3 e retome de onde parou.

Leia e baixe; não envie tarefa, não responda fórum, não altere perfil nem inscrição.

## Baixar

Baixe pelo caminho mais direto que funcionar, nesta ordem:

1. o endereço do arquivo, com a sessão do navegador (os recursos do Moodle ficam em `pluginfile.php` e as pastas oferecem "Baixar pasta");
2. o clique no recurso, pelas ferramentas do navegador, quando o endereço direto não entregar o arquivo;
3. o controle do computador, quando o arquivo só sair por um diálogo do sistema, um visualizador embutido ou um aplicativo fora do navegador. Peça o acesso só aos aplicativos necessários e diga ao pesquisador o que vai fazer na tela dele.

O navegador costuma salvar em Downloads: confira que o arquivo chegou inteiro, mova-o para a pasta da matéria com o nome da tabela e não deixe cópia para trás. Recurso que não é arquivo (página, rótulo, enunciado de tarefa, fórum) é lido e transcrito no guia.

## Levantar as disciplinas

Liste os cursos disponíveis para o pesquisador na página inicial e em "Meus cursos". Organize todos, salvo se o pedido nomear uma disciplina. Para cada curso, percorra todas as seções e abra cada recurso: arquivo, pasta, página, link, tarefa, questionário e fórum.

## Guardar

O que é transversal à administração do curso (calendário, modelos de trabalho, regulamentos, avisos gerais, formulários) vai para `00 - Geral/`. Cada disciplina vai para `materias/<SIGLA> - <Nome da disciplina>/`, na pasta do curso que as [orientações acadêmicas](../../references/orientacoes-academicas.md) do pesquisador indicarem; sem indicação, pergunte onde, oferecendo as pastas que você encontrar. Use a sigla que a ENFAM dá à disciplina.

| Arquivo | Nome |
|---|---|
| Guia da disciplina | `00 - Guia da disciplina <SIGLA>.md` |
| Plano de ensino, plano de aulas, cronograma | `00 - <o que é> - <disciplina>.<ext>` |
| Material de uma aula | `Aula <N> - <NN> <tipo> - <título>.<ext>` |
| Trabalho do pesquisador | nome que diga o que é e a versão |

Todos os arquivos da matéria ficam na mesma pasta, sem subpastas: é o nome que organiza. `<NN>` é a ordem dentro da aula, com os slides primeiro. `<tipo>` diz o que o arquivo é: Slides, Artigo, Capítulo, Vídeo, Tarefa, Grupo. No título, obra e autor quando houver. Material que não pertence a uma aula fica sem o prefixo de aula. Um curso do ambiente pode reunir várias disciplinas, uma por seção: trate cada seção como uma matéria. Arquivo que já existe com o mesmo conteúdo não é baixado de novo. Não apague nem substitua nada que já esteja na pasta do pesquisador: reorganize e acrescente; arquivo novo com nome já usado entra ao lado, com a data.

## Arquivos citados no plano de aulas

Leia o plano de aulas e o plano de ensino inteiros e liste toda leitura, vídeo e documento que eles citam. Para cada item que não está anexado ao curso, procure nesta ordem: o próprio ambiente virtual, a biblioteca digital da instituição, o repositório ou o periódico de acesso aberto que publicou o texto, a página oficial do autor ou do órgão. Baixe só de fonte que ofereça o arquivo legalmente e confira que o arquivo é a obra citada, pela autoria, pelo título e pela edição. Vídeo fica como link no guia, com transcrição quando o pesquisador pedir.

O que não estiver disponível entra no guia como pendência, com a referência completa e onde foi procurado. Não baixe de repositório de cópias não autorizadas.

## Nota de cada material

Depois de guardar e nomear os arquivos, crie a nota em Markdown de cada um, para que o material apareça na busca, nas ligações e no grafo do segundo cérebro:

```sh
uv run --with pymupdf --with python-docx --with python-pptx skills/enfam-organizar/scripts/notas_dos_materiais.py "<pasta da matéria>"
```

O script grava, ao lado de cada PDF, DOCX ou PPTX, uma nota de mesmo nome com as propriedades (disciplina, aula, tipo de material), a ligação ao arquivo original e ao guia, e o texto integral com marca de página ou de slide. Página escaneada passa por OCR quando `pdftoppm` e `tesseract` estão instalados, e a nota avisa que o texto veio de OCR. Nota que já existe não é reescrita. Ao fim, ele refaz a seção "Notas dos materiais" do guia, que serve de índice.

Rode-o de novo sempre que entrar material novo, e em seguida o das ligações entre as disciplinas.

## Resumo de cada nota

Com as notas criadas, acrescente a cada nota de leitura, de slides e de plano um resumo e as ideias-chave, acima de `## Texto` e sem alterar a transcrição. Essa fase é de volume e se confere contra o texto, por isso cabe ao papel mecânico do ambiente, o modelo mais barato que a [tabela de delegação](../../references/harness.md) indica, e não ao redator nem ao advisor. Onde o ambiente não delega, a conversa principal faz, uma nota por vez.

Passe uma nota por chamada, até três chamadas ao mesmo tempo, sempre com a mesma instrução. Agente que recebe várias notas de uma vez lê cada uma só em parte.

- ler a nota inteira; se o arquivo for grande demais, ler sumário, introdução, começo dos capítulos e conclusão, e declarar o que foi lido;
- `## Resumo`: um parágrafo de 80 a 140 palavras com o assunto, a tese ou o propósito e a conclusão; para slides e planos, o que o material cobre e em que ordem;
- `## Ideias-chave`: de 3 a 6 frases, cada uma com a página ou o slide copiado das marcas da transcrição;
- usar só o que está na nota, sem informação de memória sobre o autor ou a obra, sem avaliar o texto e sem inventar página;
- escrever em português, com frases diretas.

O agente devolve o resultado em arquivo separado; quem insere nas notas é a conversa principal, depois de conferir por amostra que cada ideia está na página indicada. Nota lida só em parte, ou transcrita por OCR, leva esse aviso junto do resumo. Ficam de fora o material dos colegas e as notas quase sem texto. Fichamento, com passagens literais e comentário, continua sendo trabalho da skill de fichamento, a pedido do pesquisador.

## Guia da disciplina

O guia é a primeira coisa que o pesquisador abre. Escreva-o a partir do que o ambiente e os planos dizem, sem acrescentar nada de memória:

- cabeçalho: nome, período, docente, carga horária, endereço do curso no ambiente virtual e da sala de aula remota, e a data em que o guia foi extraído;
- avaliação: cada item, quanto vale, como é e quando se entrega;
- tarefas do ambiente virtual, com o estado de cada uma (sem envio, enviada, corrigida);
- fóruns e o que havia neles na data;
- cronograma: aula, data, horário, modalidade, tema e atividade;
- material por aula, com o nome do arquivo guardado;
- leituras citadas e não obtidas, com a referência e o motivo.

Prazo e data vão com o dia e o mês por extenso ou em número, nunca "semana que vem".

## Ligar as disciplinas

Cada nota de material aponta só para o guia da própria disciplina. Sem ponte, as disciplinas ficam como ilhas na busca por ligações e no grafo. Com os guias escritos, rode na pasta do curso, a que contém as pastas das disciplinas:

```sh
python3 skills/enfam-organizar/scripts/ligar_disciplinas.py "<pasta do curso>"
```

O script grava em cada guia, abaixo do título, a linha que aponta para o índice do curso e para os guias das outras disciplinas, e a refaz quando entra disciplina nova. Depois confere o conjunto e lista o que impede as ligações: link sem destino, nota sem link de entrada, nota sem propriedades, guia que o índice do curso não cita e arquivo com nome quebrado, como extensão seguida de data ou acentuação decomposta. O índice é a nota `moc-*.md` da pasta do curso; outra nota entra por `--indice`.

Resolva cada pendência e rode de novo até sair "sem pendências". Nota escrita pelo pesquisador, como anotação de aula, ganha uma linha no guia da disciplina; em link antigo dela troque só o destino, sem tocar no texto. Fica como está, e vai dito na entrega, o link para nota que mora fora da pasta do curso e a ficha privada que o pesquisador não quer ligada.

A ligação de conteúdo vem do material. Quando a mesma obra ou o mesmo autor aparece em mais de uma disciplina, registre no guia de cada uma, em "Ligações com outras disciplinas", o link para a nota do material da outra, com o autor e o título como estão nos arquivos. Relação temática entre disciplinas é juízo do pesquisador e entra a pedido dele.

## Conferir e entregar

Confira que cada recurso do curso tem arquivo ou linha no guia, que os arquivos abrem e que os nomes seguem a tabela. Atualize o índice do curso do pesquisador com a disciplina e confirme que a conferência das ligações terminou sem pendências, ou diga quais ficaram e por quê. Entregue, por disciplina, quantos arquivos foram guardados, as leituras não obtidas e os prazos em aberto.

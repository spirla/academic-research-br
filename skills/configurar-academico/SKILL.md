---
name: configurar-academico
description: Configura o plugin acadêmico para quem vai usá-lo — nome completo, cargo, instituição, pastas de notas e de projetos — e forma o segundo cérebro da formação acadêmica, com as matérias e os trabalhos. Use na primeira instalação, depois de atualizar o plugin, quando o pesquisador mudar de instituição, de pasta ou de máquina, ou ao começar uma disciplina ou um trabalho novo.
---

# Configuração do plugin acadêmico

A configuração deixa registrado o que as demais skills precisariam perguntar a cada uso. Dado pessoal vai ao arquivo de orientações do pesquisador; pasta, temporário e delegação vão ao arquivo de instruções do ambiente dele (`AGENTS.md` ou `CLAUDE.md`).

## Como perguntar

O plugin chega sem nome, cargo nem instituição: tudo vem desta configuração. Pergunte pela ferramenta de perguntas do ambiente, a que mostra opções clicáveis e aceita resposta escrita: `AskUserQuestion` no Claude Code, a equivalente nos demais. Sem ferramenta assim, apresente as opções numeradas no chat.

- Dado que cabe em opções (instituição, curso, qual pasta) vai com as opções prontas, a recomendada primeiro.
- Dado livre (nome completo, orientador) vai com o campo de resposta escrita; ofereça como opção o valor que você tiver encontrado na máquina.
- Agrupe numa mesma caixa as perguntas que não dependem uma da outra, até o limite da ferramenta.
- Não pergunte o que der para descobrir.

## Levantar o que já existe

Leia as orientações acadêmicas, o arquivo de instruções do ambiente e as pastas que eles indicarem. Descubra sozinho sistema, pastas sincronizadas, pasta de notas já aberta e harness em uso.

**Procure o material acadêmico.** Antes de perguntar onde ele está, procure na pasta pessoal, em Documentos, em Downloads e nas pastas sincronizadas por pastas com nome de curso, de disciplina ou de trabalho ("mestrado", "doutorado", "TCC", "dissertação", "disciplinas", "fichamentos") e pela biblioteca do Zotero. Olhe só nomes e contagem de arquivos. Ofereça as candidatas como opções, com o caminho de cada uma, e a opção de informar outro caminho.

## Dados do pesquisador

Pergunte e registre:

- nome completo, como deve sair no cabeçalho e na autoria;
- cargo e órgão, quando o trabalho os mencionar;
- instituição, programa e curso; linha de pesquisa e orientador;
- rotinas da instituição que o pesquisador queira fixas, como padrão de viagem.

Grave em `orientacoes-academicas.md`, na raiz do segundo cérebro acadêmico, a partir do modelo de [orientações acadêmicas](../../references/orientacoes-academicas.md). Esse arquivo prevalece sobre o do pacote e não se perde nas atualizações; não edite o arquivo instalado.

## Pastas e ambiente

Defina com o pesquisador e grave no arquivo de instruções do ambiente, a partir do [modelo de procedimento](../../examples/procedimento-de-ia.md):

- pasta de notas, onde fica o segundo cérebro;
- pasta de projetos em produção, persistente e fora de pasta sincronizada;
- temporário de execução, fora de pasta sincronizada.

Resolva o caminho real de cada pasta e confira leitura e escrita antes de gravar. Recuse projeto ou temporário dentro de OneDrive, iCloud, Dropbox, Google Drive ou outra pasta sincronizada, e proponha um caminho local. Modelos e delegação já vêm do [adaptador](../../references/harness.md); registre no arquivo de instruções só o que o pesquisador quiser diferente. Se o harness for o Codex, ofereça copiar os papéis de `examples/codex-agents/` para `~/.codex/agents`.

## Segundo cérebro da formação acadêmica

O segundo cérebro é a pasta de notas em que o pesquisador reúne o que a formação produz para consulta. Forme a estrutura na configuração e acrescente uma matéria ou um trabalho quando ele começar. Crie só as pastas e notas que ele confirmar; se a pasta de notas já tiver padrão de nomes e de frontmatter, siga o dela.

**Raiz.** Uma pasta por curso ou programa, com:

- nota de índice: instituição, programa, linha de pesquisa, orientador, período e calendário, com ligação para matérias e trabalhos;
- `materias/`, uma pasta por disciplina;
- `trabalhos/`, uma pasta por artigo, TCC ou dissertação;
- `fichamentos/`, para as fichas de leitura, que servem a mais de uma matéria e a mais de um trabalho;
- `fontes/`, para os textos curados e seus localizadores.

**Matéria.** Em `materias/<disciplina>/`:

- nota de índice: disciplina, docente, período e avaliações, com ligação para as fichas e as fontes que ela usa;
- `aulas/`, para as notas de aula.

**Trabalho.** Em `trabalhos/<trabalho>/`:

- nota de índice: pergunta, orientador, prazo, destino de publicação e o caminho do projeto externo;
- `entregas/`, para as versões vigentes que servem à consulta;
- ligação para as matérias e os fichamentos de que o trabalho depende.

O manuscrito e o estado do estudo ficam no projeto externo, que `projeto` prepara; o segundo cérebro guarda só o que serve à consulta. Material que o pesquisador já tiver entra por inventário: liste o que existe, proponha o destino de cada item e mova depois da aprovação dele, sem apagar a origem.

## Apostila

Na primeira instalação e depois de cada atualização do plugin, confira a apostila pelo procedimento do [README](../../README.md), `### Apostila`, e dê ao pesquisador o aviso previsto ali.

## Conferir

Releia as orientações e o arquivo de instruções gravados e confirme que cada pasta registrada existe. Entregue ao pesquisador a lista do que ficou registrado, onde, e o que ele deixou em aberto.

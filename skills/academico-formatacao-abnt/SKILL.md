---
name: academico-formatacao-abnt
description: Gera, ajusta e confere Word no perfil ENFAM pertinente, preservando o conteúdo e aplicando normalização abrangida pelo pedido.
---

# Formatação ENFAM

Aplique o [núcleo](../../references/nucleo-academico.md). Use o arquivo indicado e o perfil pertinente ao destino, conforme [normas e regras](references/normas-e-regras.md): `enfam-rejub`, `enfam-coletanea` ou `enfam-dissertacao`. Formatação isolada não exige estudo ou roast.

1. **Prepare o arquivo.** Preserve a entrada. De Markdown, gere novo Word com `abnt-build`; de Word existente, confira-o e use procedimento de edição que preserve conteúdo. Pedido de normalização autoriza ajustes mecânicos abrangidos, sem confirmação por ocorrência. Metadados ausentes e alterações de sentido exigem fonte e alcance compatíveis.
2. **Confira a entrega.** Use `abnt-check` e `abnt-extract`, pelo [contrato da CLI](references/conferencia-docx-e-cli.md), e faça a leitura pelo [roteiro manual](references/roteiro-leitura-manual.md). Leia integralmente o trabalho na primeira conferência completa; confira referências, chamadas, fidelidade do resumo e apresentação renderizada quando disponível. Diferencie erro, indício, falso positivo e item não examinado.
3. **Corrija em lote e reconfira.** Aplique ajustes autorizados juntos. Na nova versão, repita os verificadores afetados e releia os trechos e dependências modificados. Mudança global de composição exige ampliar inspeção visual; alteração substantiva exige leitura correspondente. Relacione a conferência reaproveitada à versão anterior e as verificações novas à versão atual, sem atribuir leitura inexistente.

Entregue o Word e um quadro único dos problemas materiais ou pendências. No estudo registrado, relatórios técnico e manual alimentam a auditoria; não se duplicam como novas revisões. Preserve parâmetros editoriais fundamentados no documento ENFAM do perfil; alerta de script não autoriza modificar citação ou termo técnico.

O comando `revision-mechanical-apply` só ajusta espaços em `.txt`; outros ajustes exigem ferramenta realmente capaz. Conferência estrutural não equivale a inspeção visual. Submissão e publicação dependem de pedido próprio.

# Gates de escrita durante a revisão

Use a mesma fonte canônica versionada de `../../academico-escrita/references/gates-escrita-v2.4.json`; não mantenha uma cópia das regras nesta skill. Leia o contrato operacional em `../../academico-escrita/references/gates-escrita.md`.

Na revisão, execute o gate com `operation: review`. O resultado é parecer:
identifique regra, trecho, motivo, consequência e, quando pertinente,
alternativa. Não modifique o manuscrito, não converta concordância em
autorização e não registre escolha humana ausente. Mudanças autorizadas
pertencem à operação de aplicação da revisão e continuam vinculadas à versão
examinada.

Trate `explicit_veto` não protegido como impedimento de entrega da prosa própria. Trate `prohibited_construction` como candidato que exige leitura segundo a tabela de `## Relação com os gates` de `../../academico-escrita/references/prosa-academica.md`. A ocorrência confirmada fora de contexto protegido impede a entrega. O candidato que o parecer não avaliou também é impedimento. O relatório o conta em `counts.unassessed_prohibited` com a consequência `impediment_to_resolve_in_authorized_application`, e o parecer o lista entre os impedimentos a resolver na aplicação autorizada. Esse impedimento não trava a emissão do parecer, que continua com `review_required` e código de saída 0. A versão aplicada só é entregue depois de `final_check`, em que o candidato sem avaliação leva a `assessment_required`. Se a fase final de prosa alterar o texto aplicado, o `final_check` é o da versão resultante.

Trate `contextual_alert` como candidato que exige leitura; um falso positivo
fundamentado pode ser afastado. Trate `semantic_safeguard` e `human_choice` como
questões de sentido ou autoridade, não como detector mecânico. Preserve citação
literal, título de fonte e termo técnico; se contiverem termo vetado, sinalize o
conflito sem adulterar o original.

Não aplique a lista portuguesa mecanicamente a texto em inglês. Registre a
lacuna linguística e examine o efeito no idioma de destino. O relatório e seu
JSON não certificam autoria, originalidade, autenticidade humana, apoio
semântico ou qualidade científica.

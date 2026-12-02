# Coordenação da auditoria final

A auditoria começa depois que a versão autorizada estiver materializada pelo contrato de revisão. Fixe o arquivo realmente destinado à entrega e forneça, quando existirem, o escopo, os fichamentos, o argumento, as referências, os resultados e os formatos convertidos. Não altere provas históricas para acomodar a versão nova.

Se a entrega for artigo em .docx sob ABNT, a etapa de `$academico-formatacao-abnt` vem antes: gere e confira o .docx da versão ativa e informe na preparação o arquivo como `--format docx=...` e os relatórios da conferência por script e da leitura manual como `--material abnt-conferencia=...` e `--material abnt-leitura=...`.

Use `python <raiz-do-plugin>/scripts/academic-research audit-prepare` e siga [o contrato completo da auditoria](../../academico-revisao/references/auditoria-e-cli.md). Inclua os resultados registrados de análise e escrita entre os materiais, para que apareçam no inventário de operações usado no rascunho da declaração de IA. O projeto coordena os artefatos; o julgamento de consistência e de quais lentes reabrir pertence à skill de revisão.

No painel de retomada, mantenha separados:

- `technical: completed`: identidades, hashes, versões e inspeções técnicas declaradas foram conferidos;
- `knowledge: pending`: ainda há preocupação, nova avaliação, formato não inspecionado, política editorial ou declaração pendente.

Uma mudança local reabre a entrega ou verificação afetada. Mudança de tese, método, evidência central ou conclusão exige lente adversarial pertinente. A chegada de evidência nova preserva o resultado anterior e reabre apenas suas dependências fundamentadas. Não transforme estado técnico favorável em aprovação editorial e não publique ou submeta a partir do registro.

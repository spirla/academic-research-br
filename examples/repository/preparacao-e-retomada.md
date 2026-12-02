# Exemplo sintético: preparar, registrar e retomar

Todos os textos e eventos deste exemplo são fixtures sintéticas. Eles não representam uma decisão, resposta ou autoria humana real.

Prepare um diretório temporário autorizado a partir de `escopo-sintetico.json`:

```text
python <raiz-do-plugin>/academic_research/repository.py prepare \
  --destination <diretório-temporário-do-artigo> \
  --scope-file <raiz-do-plugin>/examples/repository/escopo-sintetico.json
```

Depois de a IA formular uma proposta e uma pergunta no cenário controlado, registre cada evento separadamente com `proposal` e `question`, ambos com `--synthetic`. A resposta sintética usa `response --reply-to <id-da-pergunta> --synthetic`; ela encerra a pendência indicada, mas ainda não cria decisão.

Para demonstrar uma mudança de interpretação, o cenário registra uma manifestação separada:

```text
python <raiz-do-plugin>/academic_research/repository.py record \
  --destination <diretório-temporário-do-artigo> \
  --kind decision \
  --object interpretation \
  --supersedes <id-da-proposta> \
  --text "DECISÃO SINTÉTICA: o ensaio tratará da responsabilidade por revisar afirmações." \
  --synthetic
```

Uma nova invocação usa `resume --destination <diretório-temporário-do-artigo>`. A saída conserva a proposta anterior como superada, a decisão sintética com seu evento-fonte, perguntas ainda sem resposta e a próxima entrega. Nenhum desses rótulos autentica identidade ou comprova participação humana fora do teste.

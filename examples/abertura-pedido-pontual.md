# Exemplo sintético: pedido pontual já delimitado

Este exemplo é uma fixture de documentação. Não corresponde a uma manifestação humana observada fora do cenário de teste.

Pedido em linguagem natural:

> Quero comparar duas formulações deste parágrafo sem ampliar o estudo.

Use modalidade leve. Se o pedido já contiver objetivo, objeto e limite suficientes, não percorra todas as lentes do grilling nem crie uma pergunta para preencher um formulário. A abertura mínima pode omitir `--question`:

```text
python <raiz-do-plugin>/scripts/academic-research open \
  --workspace <diretório-de-registros> \
  --idea "Quero comparar duas formulações deste parágrafo sem ampliar o estudo." \
  --mode leve
```

O registro leve conserva identidade e versão para retomada, mas não cria estrutura de manuscrito, protocolo experimental ou revisão sistemática. Uma dispensa expressa de grilling adicional usa `waive` e permanece registrada como `dispensado`, sem estado de conclusão.

# Yelp - Análise de Sentimento

Pipeline de dados que classifica o sentimento (positivo, negativo ou neutro) das avaliações do Yelp Open Dataset com o
VADER. Ele converte os arquivos JSON brutos em Parquet, processa as avaliações em blocos e em paralelo e orquestra tudo
com o Prefect. O objetivo era simular uma arquitetura de Big Data em ambiente local.

Trabalho do MBA em Data Science & Advanced Analytics da Faculdade Impacta (set-out/2024). O pipeline, a classificação e a
orquestração foram feitos por Luigi Lago. O painel em Power BI construído depois sobre os resultados foi feito por outro
integrante do grupo e não está neste repositório.

## Arquitetura

O pipeline tem três camadas de dados, como em uma arquitetura de Big Data:

| Camada | Conteúdo |
|---|---|
| `data/raw/` | `business.json` e `review.json` originais do Yelp |
| `data/staging/` | Parquet convertido em blocos de 100 mil avaliações |
| `data/processed/` | Avaliações com escore e sentimento, arquivo consolidado e relatório de validação |

```bash
yelp_sentiment_analysis/
├── data/{raw,staging,processed}/
├── flows/
│   ├── convert_data_flow.py        # JSON -> Parquet (Prefect)
│   └── sentiment_analysis_flow.py  # sentimento -> consolidação -> validação (Prefect)
├── my_project/
│   ├── paths.py                    # caminhos das camadas, a partir da raiz do projeto
│   ├── data_processing.py          # conversão e limpeza básica
│   ├── sentiment_analysis.py       # VADER em paralelo e consolidação
│   └── validation.py               # comparação do VADER com as estrelas do usuário
└── tests/test_pipeline.py          # testes com dados sintéticos
```

## Como executar

Baixe `business.json` e `review.json` em <https://www.yelp.com/dataset> (é preciso aceitar os termos de uso do Yelp) e
coloque-os em `data/raw/`.

```bash
pip install pandas numpy pyarrow vaderSentiment prefect
python flows/convert_data_flow.py
python flows/sentiment_analysis_flow.py
```

O segundo fluxo imprime quantas avaliações foram processadas e em quanto tempo. Ele também grava
`data/processed/validation_report.json`, com a concordância entre o VADER e as estrelas.

Para acompanhar a execução na interface do Prefect: `prefect server start`.

## Validação do VADER

O VADER classifica por léxico e não foi treinado nos dados do Yelp. Para saber o quanto ele acerta, o pipeline compara a
classificação com a nota que o próprio usuário deu: 1-2 estrelas contam como negativo, 3 como neutro e 4-5 como positivo.
O relatório traz:

- acurácia;
- F1 por classe e F1 macro;
- matriz de confusão;
- correlação de Spearman entre o escore `compound` e as estrelas.

## Testes

```bash
pip install pytest
python -m pytest -q
```

Os testes usam um conjunto sintético pequeno. Eles cobrem os limiares de classificação, a preservação da caixa alta, o
fluxo completo com blocos menores que o número de processos, a consolidação e a validação.

## Correções de dezembro de 2026

| Problema na versão de 2024 | Correção |
|---|---|
| A consolidação chamava `.glob` em uma string e nunca rodava; o erro era engolido pelo `except` | Caminhos com `pathlib` e teste de ponta a ponta |
| Todo erro era impresso e ignorado, então o Prefect marcava sucesso mesmo com falha | As funções levantam exceções e o Prefect registra a falha |
| O texto ia para minúsculas antes do VADER, que usa a caixa alta como intensificador | O texto mantém a caixa original |
| O analisador do VADER era recriado a cada avaliação | Um analisador por processo |
| A divisão em pedaços quebrava quando um bloco tinha menos linhas que processos | Divisão por posições, sem passo zero |
| Caminhos misturavam `data/` e `../data/` | Caminhos resolvidos a partir da raiz do projeto (`paths.py`) |
| Não havia nenhuma medida de qualidade | Validação contra as estrelas e registro de volume e tempo |

## Limitações

- As estrelas são um rótulo aproximado: uma avaliação de 3 estrelas pode ter texto claramente positivo ou negativo.
- O VADER foi feito para inglês e para textos curtos de redes sociais; em avaliações longas o escore `compound` tende a saturar perto de -1 ou 1, porque soma muitas palavras.
- A classe neutra é a mais difícil para um classificador por léxico.
- Este repositório não guarda os resultados da execução de 2024. Para ter volume, tempo e qualidade medidos, é preciso
  rodar os dois fluxos de novo.

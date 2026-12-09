# Projeto ANP — Análise de Preços de Combustíveis

[![CI](https://github.com/apcondessa/ANP_analise_dados/actions/workflows/ci.yml/badge.svg)](https://github.com/apcondessa/ANP_analise_dados/actions/workflows/ci.yml)
[![Dashboard online](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://anp-combustiveis.streamlit.app/)

**📊 Dashboard interativo online: <https://anp-combustiveis.streamlit.app/>**

Projeto de **Data Analytics** desenvolvido para explorar dados de preços de combustíveis comercializados no Brasil, com foco em análise exploratória, estatística descritiva e visualização.

A base utilizada é composta por arquivos disponibilizados pela **Agência Nacional do Petróleo, Gás Natural e Biocombustíveis (ANP)**. O projeto organiza os dados brutos, prepara uma base para análise e gera indicadores e visualizações sobre preços, produtos, estados e bandeiras.

## 🇬🇧 English summary

**Fuel price analysis in Brazil (2021–2025)** using open data from ANP, the Brazilian National Agency of Petroleum, Natural Gas and Biofuels: 4.3 million retail prices collected at gas stations across all 27 states.

**What the project does**

- Downloads the ANP files automatically, then cleans and standardizes them (encodings, decimal commas, units, invalid rows and duplicates).
- Runs the same pipeline in **Python (pandas)** and in **SQL (PostgreSQL)**; automated tests check that both produce identical results.
- Analyzes prices by fuel, state, region and year, in nominal and inflation-adjusted terms (IPCA), and publishes an **interactive Streamlit dashboard**: <https://anp-combustiveis.streamlit.app/>
- Applies **time series machine learning**: anomaly detection (robust z-score + Isolation Forest) and 12-week price forecasts (gradient boosting, ETS and baselines), validated with a rolling-origin backtest.
- Includes 85 automated tests (pytest) and continuous integration with GitHub Actions.

**Key findings**

1. Prices peaked in mid-2022 and then dropped sharply: regular gasoline averaged R$ 7.29/liter in May 2022 and R$ 4.86 in October.
2. After adjusting for inflation (IPCA, +32.8% over the period), only diesel became more expensive: comparing 2025 with 2021 yearly averages, diesel rose 5.6% in real terms, while gasoline fell 14.7% and ethanol fell 23.2% (in nominal terms: +31%, +6% and −4.6%).
3. Ethanol became more competitive (from 79% to 69% of the gasoline price between 2021 and 2024), but in 2025 it was worth choosing (below 70% of the gasoline price) in only 4 states: MS, MT, SP and PR.
4. The North is the most expensive region: in 2025, gasoline cost 10% more and ethanol 20% more than in the Southeast.
5. Unsupervised anomaly detection flagged 332 weekly anomalies (1% of weeks), matching known shocks (Petrobras price hikes in Mar/2022 and Aug/2023, the ICMS tax cut in Jul/2022, ICMS increases in Feb/2024 and Feb/2025). For forecasting, the naive "last price" baseline is hard to beat; an ensemble of the baseline and gradient boosting reduced the error by 2% (MAPE 1.69% vs 1.72%) and nearly removed its bias.

**Tech stack:** Python, pandas, PyArrow/Parquet, scikit-learn, statsmodels, Matplotlib, Seaborn, Altair, Streamlit, PostgreSQL/SQL, pytest, Ruff, GitHub Actions.

*The rest of this README is in Portuguese.*

## Sumário

- [Objetivos](#objetivos)
- [Principais insights (2021–2025)](#principais-insights-20212025)
- [Resultados](#resultados)
- [Séries temporais: anomalias e previsões (machine learning)](#séries-temporais-anomalias-e-previsões-machine-learning)
- [Produtos analisados](#produtos-analisados)
- [Tecnologias](#tecnologias)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Requisitos](#requisitos)
- [Obtendo os dados](#obtendo-os-dados)
- [Como executar](#como-executar)
- [Fluxo de dados](#fluxo-de-dados)
- [Preparação dos dados](#preparação-dos-dados)
- [Testes](#testes)
- [Análises realizadas](#análises-realizadas)
- [Visualizações](#visualizações)
- [Correção pela inflação (IPCA)](#correção-pela-inflação-ipca)
- [Dashboard interativo (Streamlit)](#dashboard-interativo-streamlit)
- [Banco de dados (PostgreSQL)](#banco-de-dados-postgresql)
- [Notebooks](#notebooks)
- [Possíveis próximos passos](#possíveis-próximos-passos)
- [Projeto para portfólio](#projeto-para-portfólio)
- [Autoria](#autoria)
- [Licença](#licença)

## Objetivos

- Organizar e tratar os dados de preços de combustíveis.
- Analisar a distribuição dos valores de venda.
- Comparar preços entre estados e produtos.
- Avaliar a evolução dos preços ao longo do período disponível.
- Identificar a quantidade de bandeiras distintas por estado.
- Criar visualizações que facilitem a interpretação dos dados.
- Detectar anomalias e prever preços com séries temporais e machine learning.

## Principais insights (2021–2025)

Base: 4,3 milhões de preços coletados pela ANP em postos de todo o país, de janeiro de 2021 a dezembro de 2025.

1. **2022 foi o ano do pico, seguido de uma queda brusca.** O preço médio mensal da gasolina comum chegou a **R$ 7,29/litro em maio de 2022** e caiu para **R$ 4,86 em outubro**, um recuo de um terço em cinco meses. O diesel S10 teve o pico um pouco depois (**R$ 7,60 em julho de 2022**). Em valores corrigidos pela inflação, o pico da gasolina equivale a **R$ 8,41** em reais de dezembro de 2025. A queda coincide com a redução dos tributos estaduais (ICMS) sobre combustíveis em meados de 2022.

2. **Descontada a inflação, só o diesel ficou mais caro.** De 2021 a 2025, o IPCA acumulou **32,8%**. Comparando a média de 2025 com a de 2021:

   | Combustível | Variação nominal | **Variação real** (descontado o IPCA) |
   |---|---|---|
   | Diesel | +31,1% | **+5,6%** |
   | GNV | +21,9% | **−2,2%** |
   | Gasolina comum | +6,1% | **−14,7%** |
   | Etanol | −4,6% | **−23,2%** |

   Ou seja: em termos reais, gasolina e etanol ficaram **mais baratos** do que em 2021, que foi um ano de preços muito altos. O diesel foi o único que subiu acima da inflação; como ele move o transporte de cargas, esse aumento tende a se espalhar para o preço de outros produtos. (Valores reais em reais de dezembro de 2025; veja a seção [Correção pela inflação](#correção-pela-inflação-ipca).)

3. **O etanol ficou mais competitivo, mas só compensa em poucos estados.** Pela regra prática, o etanol vale a pena quando custa menos de **70% do preço da gasolina** (ele rende menos por litro). No Brasil, essa razão caiu de **79% em 2021 para 69% em 2024** e ficou em **71% em 2025**. O número de estados abaixo de 70% passou de **0 (2021) para 9 (2024)** e, em 2025, ficou em **4: MS, MT, SP e PR**, estados com grande produção de etanol (de cana ou de milho). No Amapá, o etanol custou **90%** do preço da gasolina.

4. **A Região Norte é a mais cara.** Em 2025, a gasolina comum custou em média **R$ 6,72 no Norte** contra **R$ 6,12 no Sudeste** (+10%), e o etanol, **R$ 5,09 contra R$ 4,24** (+20%). Entre os estados, a gasolina mais cara foi a do **Acre (R$ 7,67)** e a mais barata, a do **Piauí (R$ 5,93)**: uma diferença de **29%**.

5. **O GNV subiu forte e depois estabilizou.** Alta de **30% em 2022**, e variação de apenas **−0,6% em 2025**. Atenção: em vários estados há pouquíssimas coletas de GNV (RO, RR, PA e GO têm só 1 cada), por isso as comparações entre estados valem apenas para os que têm muitas coletas, como RJ e SP.

6. **São Paulo e Paraná têm a maior variedade de bandeiras** (24 e 23 distribuidoras diferentes), enquanto o Amapá tem apenas 5.

| Etanol como % da gasolina por estado (2025) | Variação anual do preço médio |
|---|---|
| ![Razão etanol/gasolina](outputs/razao_etanol_gasolina_por_estado.png) | ![Variação anual](outputs/variacao_anual_precos.png) |

| Preço médio por região (2025) |
|---|
| ![Preço por região](outputs/preco_medio_por_regiao.png) |

| Preço nominal x corrigido pela inflação |
|---|
| ![Nominal x real](outputs/precos_nominais_vs_reais.png) |

**Limitações:** as análises usam preços **nominais**, exceto onde está indicado que foram corrigidos pelo IPCA (insights 1 e 2 e o gráfico nominal x real); as médias são **simples**, de todos os preços coletados, sem ponderar pelo volume vendido em cada posto; e os dados vêm da amostra de postos pesquisada pela ANP, não de todos os postos do país.

## Resultados

| Evolução do preço por produto | Bandeiras por estado |
|---|---|
| ![Evolução dos preços](outputs/grafico_produto_data_coleta_valor_venda.png) | ![Bandeiras por estado](outputs/quantidade_bandeiras_por_estado.png) |

## Séries temporais: anomalias e previsões (machine learning)

Com as séries semanais de preço (Brasil e cada estado), o projeto **detecta semanas anômalas** e **prevê o preço das próximas 12 semanas**. São 145 séries: 6 do Brasil e 139 de produto × estado com coletas suficientes (o GNV entra em só 10 estados). O passo a passo, com as decisões e os testes que deram errado, está no notebook [`Series_temporais_ML.ipynb`](notebooks/Series_temporais_ML.ipynb).

**Anomalias.** Uma semana é anômala quando dois métodos concordam: um **z-score robusto** (a variação da semana foge do padrão dos 6 meses anteriores, medido com mediana e MAD, ou o estado se descola do preço nacional) e um **Isolation Forest**, modelo não supervisionado de machine learning que isola as combinações mais raras de variação. O cálculo de cada semana usa só o passado, como um sistema de alerta funcionaria na prática.

- **332 semanas anômalas** (cerca de 1% das semanas avaliadas): **250 em choques nacionais** (pelo menos 30% dos estados afetados na mesma semana) e **82 locais**.
- Sem saber de nenhum evento, o método marca justamente os grandes choques do período: o reajuste da Petrobras em **março de 2022**, o corte do ICMS em **julho de 2022**, o reajuste de **agosto de 2023** (diesel +26% nas refinarias) e os aumentos do ICMS fixo por litro em **fevereiro de 2024** e **fevereiro de 2025**.
- As anomalias locais se concentram no **etanol** (43), que depende da safra e da oferta regional, e no **GNV** (17), com poucos postos por estado. A maior da base é local: o GNV em Pernambuco subiu 22% na semana de 06/11/2023.

**Previsão.** Quatro modelos foram comparados num **backtest**: em 24 datas de 2024 e 2025, cada modelo só viu os dados até aquela data e previu as 12 semanas seguintes, que foram comparadas com o preço real (166 mil previsões no total).

| Modelo | Erro médio (MAPE) | Ganho sobre o ingênuo | Viés |
|---|---|---|---|
| Ingênuo (repete o último preço) | 1,72% | — | −0,50% |
| ETS (tendência amortecida, estatístico) | 1,82% | −5,8% | −0,38% |
| Gradient Boosting (machine learning, modelo global) | 1,72% | +0,4% | −0,07% |
| **Combinado (média do ingênuo e do ML)** | **1,69%** | **+2,1%** | −0,28% |

- **Repetir o último preço é muito difícil de vencer**: o preço de combustível muda em degraus (reajustes, impostos) que não dão sinal prévio no histórico. O erro vai de cerca de 0,75% uma semana à frente a 2,4% doze semanas à frente.
- O **modelo combinado** foi o melhor em 4 dos 6 combustíveis; o Gradient Boosting sozinho, no etanol; e o ingênuo, no GNV. O ML praticamente elimina o viés para baixo do ingênuo, que não acompanha a inflação.
- A primeira versão do Gradient Boosting errava 40% a 60% mais que o ingênuo: com só 5 anos de dados, ele "decorava" o regime de 2021–2022. Árvores rasas, regularização, menos variáveis (sem sazonalidade) e peso maior para semanas recentes corrigiram isso.
- Para o Brasil, a previsão até **março de 2026** é de preços praticamente estáveis, com intervalo de 80% de cerca de −3% a +5% em relação ao último preço (mais largo no etanol). O intervalo vem dos erros do próprio backtest.

| Anomalias no preço semanal do Brasil | Previsão para as próximas 12 semanas |
|---|---|
| ![Anomalias](outputs/anomalias_preco_semanal_brasil.png) | ![Previsão](outputs/previsao_preco_semanal_brasil.png) |

| Erro do backtest por horizonte |
|---|
| ![Erro por horizonte](outputs/previsao_erro_por_horizonte.png) |

Para gerar (a partir da base tratada, leva cerca de 2 minutos):

```bash
python src/modelagem.py --graficos     # ou: python src/main.py --ml --graficos
```

Os resultados ficam em `dashboard/dados/` e aparecem na aba **Previsões e anomalias** do dashboard.

**Limitações:** os modelos usam só o histórico de preços; os grandes movimentos vêm de decisões externas (Petrobras, impostos, câmbio, petróleo) que não estão nos dados. Os valores são nominais.

## Produtos analisados

- Gasolina (comum)
- Gasolina aditivada
- Diesel
- Diesel S10
- Etanol
- GNV

> A disponibilidade de cada produto depende dos registros presentes nos arquivos da ANP utilizados no projeto.

## Tecnologias

- Python
- Pandas
- Matplotlib
- Seaborn
- PyArrow (formato Parquet)
- scikit-learn (Isolation Forest e Gradient Boosting) e statsmodels (ETS): séries temporais
- PostgreSQL e SQL (scripts em `sql/` e notebook `Geracao_insights.ipynb`)
- Jupyter Notebook
- Streamlit e Altair (dashboard interativo)
- pytest e Ruff (testes e verificação de estilo)
- GitHub Actions (integração contínua)
- Git/GitHub

## Estrutura do projeto

```text
ANP_analise_dados/
│
├── dashboard/                       # Dashboard interativo (Streamlit)
│   ├── app.py                       # Interface: filtros, indicadores e gráficos
│   ├── logica.py                    # Cálculos do dashboard
│   ├── dados/                       # Resumos, anomalias e previsões usados pelo dashboard (versionado)
│   └── requirements.txt             # Dependências do dashboard
│
├── data/
│   ├── raw/                         # CSVs originais da ANP (não versionados)
│   ├── processed/                   # Base tratada (gerada pelo src, não versionada)
│   │   └── dados_anp_tratados.parquet
│   └── referencia/
│       └── ipca_mensal.csv          # IPCA mensal do IBGE (versionado)
│
├── notebooks/
│   ├── Geracao_insights.ipynb       # Análise exploratória e indicadores
│   ├── Series_temporais_ML.ipynb    # Anomalias e previsões (machine learning)
│   └── Tecnicas_visualizacao.ipynb  # Visualizações
│
├── outputs/                         # Gráficos gerados (PNG)
│
├── sql/                             # Scripts SQL (PostgreSQL)
│   ├── 01_criar_tabelas.sql         # Esquema, staging e tabela final
│   ├── 02_transformar.sql           # Tratamento dos dados em SQL
│   └── 03_consultas_analise.sql     # Análises em SQL
│
├── src/                             # Código Python reutilizável
│   ├── __init__.py
│   ├── analysis.py                  # Estatísticas descritivas
│   ├── anomalias.py                 # Detecção de anomalias (z-score robusto + Isolation Forest)
│   ├── carregar_banco.py            # Carrega os CSVs no PostgreSQL
│   ├── dashboard_dados.py           # Gera o resumo usado pelo dashboard
│   ├── data_processing.py           # Leitura e tratamento dos CSVs
│   ├── download.py                  # Baixa os CSVs do site da ANP
│   ├── inflacao.py                  # IPCA: download e correção dos preços
│   ├── main.py                      # Executa o fluxo completo
│   ├── modelagem.py                 # Etapa de séries temporais: anomalias, backtest e previsões
│   ├── previsao.py                  # Modelos de previsão e backtest
│   ├── series_temporais.py          # Séries semanais por produto (Brasil e estados)
│   └── visualization.py             # Gráficos
│
├── tests/                           # Testes automatizados (pytest)
│
├── requirements/
│   ├── requirements.txt             # Dependências do projeto
│   └── requirements-dev.txt         # + ferramentas de teste e estilo
│
├── .github/workflows/ci.yml         # Testes automáticos no GitHub (CI)
├── .env.example                 # Modelo das variáveis do banco (copie para .env)
├── .gitignore
├── LICENSE                          # Licença MIT
├── pyproject.toml                   # Configuração do pytest e do Ruff
└── README.md
```

## Requisitos

- **Python 3.11 ou superior** (o projeto foi desenvolvido com Python 3.14).
- Cerca de **2 GB de memória RAM livre** (pico medido: 1,7 GB) e **1 GB de disco** para os dados brutos.

## Obtendo os dados

Os CSVs da ANP **não estão neste repositório** (somam cerca de 750 MB).

**Forma automática (recomendada):** na raiz do projeto, com o ambiente virtual ativo, execute:

```bash
python src/download.py
```

O script baixa os 10 semestres de 2021 a 2025, extrai os arquivos `.zip` e salva os CSVs em `data/raw/` (`ca-2021-01.csv`, `ca-2021-02.csv`, ...). Arquivos já baixados são pulados e, se a conexão cair no meio, o download continua de onde parou. Leva alguns minutos. Para outro período: `python src/download.py --inicio 2023 --fim 2024`.

**Forma manual:**

1. Acesse a série histórica de preços de combustíveis da ANP:
   <https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis>
2. Baixe os **10 arquivos semestrais de 2021 a 2025** (1º e 2º semestre de cada ano), na seção de combustíveis automotivos. A partir de 2022 os arquivos vêm compactados (`.zip`): extraia o CSV de cada um. Atenção: o link do **1º semestre de 2022** se chama `precos-semestrais-ca.zip` (e não `ca-2022-01`).
3. Coloque os arquivos, sem alterar o conteúdo, na pasta `data/raw/`. O nome dos arquivos não importa: o código lê todos os `*.csv` da pasta.

> Os números deste projeto foram obtidos com esses 10 arquivos. Usar outro período, ou repetir um semestre, altera os resultados.

Formato esperado dos CSVs: separador `;`, decimal com vírgula, datas `dd/mm/aaaa`. O código aceita arquivos em UTF-8 (com ou sem BOM) e em latin1.

## Como executar

### 1. Clonar o repositório

```bash
git clone https://github.com/apcondessa/ANP_analise_dados.git
cd ANP_analise_dados
```

### 2. Criar e ativar o ambiente virtual

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Windows (CMD):

```cmd
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Instalar as dependências

```bash
pip install -r requirements/requirements.txt
```

### 4. Baixar os dados

```bash
python src/download.py
```

Ou siga a forma manual da seção [Obtendo os dados](#obtendo-os-dados).

### 5. Executar

Na raiz do projeto:

```bash
python src/main.py
```

O script irá:

1. ler os CSVs presentes em `data/raw/`;
2. tratar os dados;
3. salvar a base em `data/processed/dados_anp_tratados.parquet` e o resumo do dashboard em `dashboard/dados/`;
4. apresentar estatísticas por produto e ano;
5. apresentar a quantidade de bandeiras por estado;
6. apresentar a variação anual dos preços, a média por região e a razão etanol/gasolina por estado.

Para **também gerar todos os gráficos** em `outputs/`:

```bash
python src/main.py --graficos
```

O fluxo completo, com os gráficos, leva menos de 1 minuto. Ele gera 17 imagens PNG:

- `<produto>_valor_venda.png`: boxplot geral de cada um dos 6 produtos;
- `<produto>_valor_venda_por_estado.png`: boxplot por estado de cada produto;
- `quantidade_bandeiras_por_estado.png`;
- `grafico_produto_data_coleta_valor_venda.png`;
- `razao_etanol_gasolina_por_estado.png`, `preco_medio_por_regiao.png` (ano mais recente da base);
- `variacao_anual_precos.png`.

Para **também detectar anomalias e prever preços** (séries temporais com machine learning, cerca de 2 minutos a mais):

```bash
python src/main.py --ml --graficos
```

Com `--graficos`, essa etapa gera mais 3 imagens: `anomalias_preco_semanal_brasil.png`, `previsao_preco_semanal_brasil.png` e `previsao_erro_por_horizonte.png`. Veja a seção [Séries temporais](#séries-temporais-anomalias-e-previsões-machine-learning).

### Resultado esperado

Ao final da etapa de preparação, o script informa algo como:

```text
4,331,306 linhas lidas em 10 arquivos | 9,114 descartadas (linhas vazias ou sem data/produto/valor) | 10 duplicadas removidas
Base tratada: 4,322,182 linhas x 11 colunas
```

As 9.114 linhas descartadas são linhas totalmente vazias no final de um dos arquivos da ANP. As 10 duplicadas são registros idênticos (mesmo posto, produto, data e preço) que aparecem duas vezes. Se você obtiver esses mesmos totais, a base foi reproduzida corretamente.

## Fluxo de dados

```text
Site da ANP
        ↓
src/download.py          (download e extração dos .zip)
        ↓
data/raw/                (CSVs brutos)
        ↓
src/data_processing.py   (leitura, tratamento e padronização)
        ↓
data/processed/dados_anp_tratados.parquet
        ↓
src/analysis.py          (estatísticas descritivas)
        ↓
src/visualization.py     (gráficos)
        ↓
outputs/

data/processed/dados_anp_tratados.parquet
        ↓
src/series_temporais.py  (séries semanais: Brasil e estados)
        ↓
src/anomalias.py         (z-score robusto + Isolation Forest)
src/previsao.py          (ingênuo, ETS, Gradient Boosting, combinado + backtest)
        ↓
dashboard/dados/         (anomalias e previsões para o dashboard) e outputs/
```

## Preparação dos dados

O módulo `src/data_processing.py` concentra as etapas de preparação da base:

- leitura dos arquivos CSV (apenas as colunas necessárias, para economizar memória);
- tratamento de diferentes encodings e remoção do BOM;
- padronização dos nomes das colunas;
- seleção das variáveis utilizadas na análise;
- conversão da data de coleta;
- conversão do valor de venda para formato numérico;
- padronização de produto, estado e bandeira;
- remoção de registros sem informações essenciais;
- remoção de registros duplicados;
- padronização da unidade de medida (o GNV é vendido em R$/m³; os demais combustíveis, em R$/litro);
- criação das variáveis `ano` e `mes`;
- conversão das colunas de texto repetitivo para o tipo `category` (a base ocupa cerca de 120 MB na memória, contra 1,7 GB antes);
- armazenamento da base tratada em **Parquet** (cerca de 23 MB em disco e carregada em menos de 1 segundo; o Pickle anterior tinha 290 MB).

Exemplo de uso no Python (a partir da raiz do projeto):

```python
from src.data_processing import carregar_csvs, carregar_parquet, salvar_parquet

df = carregar_csvs("data/raw")
salvar_parquet(df, "data/processed/dados_anp_tratados.parquet")

# nas próximas vezes, basta carregar a base já tratada:
df = carregar_parquet("data/processed/dados_anp_tratados.parquet")
```

Colunas da base tratada: `data_coleta`, `regiao`, `estado`, `municipio`, `cnpj` (do posto), `bandeira`, `produto`, `valor_venda`, `unidade`, `ano`, `mes`.

## Testes

Os testes ficam em `tests/` e usam CSVs pequenos de exemplo, criados no próprio teste (não precisam dos dados da ANP nem de internet). Eles conferem, entre outros pontos: leitura em UTF-8 com BOM e em latin1, conversão de valores com vírgula e de datas `dd/mm/aaaa`, descarte de linhas vazias, remoção de duplicatas, padronização da unidade do GNV, os cálculos das análises, a geração dos 17 gráficos, o download (incluindo a retomada após uma queda de conexão) o dashboard (o resumo mensal dá as mesmas médias da base completa, e a interface abre e responde aos filtros sem erros) e as séries temporais. Para estas, uma base sintética recebe choques conhecidos, e os testes conferem que eles são encontrados e classificados (local ou nacional), que o z-score só usa o passado, que o treino dos modelos nunca enxerga semanas posteriores à data de corte do backtest e que a aba de previsões calcula os mesmos erros do backtest.

```bash
pip install -r requirements/requirements-dev.txt
pytest            # roda os testes
ruff check .      # verifica o estilo do código
```

Os testes dos scripts SQL (`tests/test_banco.py`) precisam de um PostgreSQL e só rodam quando a variável `ANP_TESTE_BANCO=1` está definida, com as variáveis `DB_*` apontando para um **banco de teste** (eles apagam e recriam a tabela `anp.preco_combustivel`). Eles conferem que a carga em SQL gera as mesmas linhas que o Python e que cada consulta de `03_consultas_analise.sql` dá o mesmo resultado que a função de mesmo nome em `src/analysis.py`.

A cada push e pull request, o GitHub Actions roda esses mesmos comandos em Python 3.11 e 3.13, e os testes do banco em um PostgreSQL 16 temporário (arquivo `.github/workflows/ci.yml`). O selo **CI** no topo deste README mostra se a última verificação passou.

## Análises realizadas

O módulo `src/analysis.py` disponibiliza funções para:

### Estatística por produto e ano

Calcula valor mínimo, máximo e médio.

```python
from src.analysis import estatistica_por_produto

resultado = estatistica_por_produto(df)
```

### Estatística por estado

Permite comparar mínimo, máximo e média dos preços por produto, ano e estado.

```python
from src.analysis import estatistica_por_estado

resultado = estatistica_por_estado(df)
```

### Bandeiras por estado

Conta a quantidade de bandeiras distintas identificadas em cada estado.

```python
from src.analysis import bandeiras_por_estado

resultado = bandeiras_por_estado(df)
```

### Variação anual

Preço médio de cada produto por ano e a variação (%) em relação ao ano anterior.

```python
from src.analysis import variacao_anual

resultado = variacao_anual(df)
```

### Média por região

Preço médio de cada produto por região (Norte, Nordeste, Centro-Oeste, Sudeste e Sul), opcionalmente de um ano.

```python
from src.analysis import media_por_regiao

resultado = media_por_regiao(df, ano=2025)
```

### Dispersão de preços por estado

Diferença entre os percentis 95 e 5 do preço de um produto em cada estado (mede o quanto os preços variam dentro do estado), com o número de coletas. Os percentis evitam que poucos valores extremos dominem o resultado.

```python
from src.analysis import amplitude_por_estado

resultado = amplitude_por_estado(df, "GASOLINA", ano=2025)
```

### Razão etanol/gasolina

Preço médio do etanol dividido pelo da gasolina comum em cada estado. A coluna `compensa_etanol` indica se a razão ficou abaixo de 70%.

```python
from src.analysis import razao_etanol_gasolina

resultado = razao_etanol_gasolina(df, ano=2025)
```

## Visualizações

O módulo `src/visualization.py` reúne funções para geração de gráficos:

- evolução do preço médio mensal por produto, com o GNV (R$/m³) em painel separado dos combustíveis líquidos (R$/litro);
- boxplot geral e por estado de cada produto, com a unidade no título, os estados ordenados pela mediana do preço e o número de coletas de cada estado;
- quantidade de bandeiras por estado;
- razão etanol/gasolina por estado, com a linha de 70%;
- variação anual do preço médio de cada produto (mapa de calor);
- preço médio dos combustíveis líquidos por região.

Quando uma pasta de saída é informada, o gráfico é salvo em PNG e a figura é fechada.

```python
from src.analysis import bandeiras_por_estado, razao_etanol_gasolina
from src.visualization import (
    boxplot_produto_estado,
    boxplot_produto_geral,
    grafico_bandeiras_estado,
    grafico_razao_etanol_gasolina,
    linha_precos_por_produto,
)

boxplot_produto_estado(df, "DIESEL S10", "outputs")
boxplot_produto_geral(df, "DIESEL S10", "outputs")
grafico_bandeiras_estado(bandeiras_por_estado(df), "outputs")
linha_precos_por_produto(df, "outputs")
grafico_razao_etanol_gasolina(razao_etanol_gasolina(df, 2025), 2025, "outputs")
```

## Correção pela inflação (IPCA)

Comparar o preço de 2021 com o de 2025 sem descontar a inflação exagera os aumentos: no período, o **IPCA** (índice oficial de inflação, calculado pelo IBGE) acumulou **32,8%**. Por isso, o projeto também calcula os **preços reais**, todos em reais de **dezembro de 2025**:

```text
preço real = preço nominal × IPCA de dez/2025 ÷ IPCA do mês da coleta
```

- O índice mensal está em `data/referencia/ipca_mensal.csv` (60 meses, tabela 1737 do IBGE). Ele fica no repositório, então nada precisa ser baixado. Um teste confere que o arquivo reproduz a inflação anual oficial de 2022 (5,79%), 2023 (4,62%) e 2024 (4,83%).
- Para atualizar o índice (por exemplo, quando sair 2026): `python src/inflacao.py --fim 202612`.
- `python src/main.py` mostra as médias anuais nominais e reais lado a lado e gera o gráfico `precos_nominais_vs_reais.png`.
- No **dashboard**, a chave **Corrigir pela inflação (IPCA)** mostra todos os gráficos e indicadores em reais de dezembro de 2025.

```python
from src.inflacao import carregar_ipca, deflacionar
from src.analysis import variacao_anual_real, variacao_no_periodo

df_real = deflacionar(df, carregar_ipca())   # acrescenta a coluna valor_real
variacao_anual_real(df_real)                 # médias anuais nominal e real, com variações
variacao_no_periodo(df_real)                 # primeiro x último ano, nominal e real
```

## Dashboard interativo (Streamlit)

**Acesse online: <https://anp-combustiveis.streamlit.app/>** (não precisa instalar nada)

[![Dashboard](dashboard/screenshot.png)](https://anp-combustiveis.streamlit.app/)

O dashboard permite explorar os preços escolhendo o **combustível**, as **regiões**, os **estados** e o **período**. Ele mostra:

- **indicadores**: preço médio, variação entre o primeiro e o último mês, estado mais caro e mais barato;
- **Evolução**: preço médio mensal, com a opção de comparar regiões ou até 8 estados;
- **Estados**: ranking do preço médio por estado;
- **Etanol x Gasolina**: em quais estados o etanol compensa (regra dos 70%) no período escolhido;
- **Regiões**: preço médio por região;
- **Previsões e anomalias**: preço semanal do Brasil ou de um estado, com as semanas anômalas marcadas e a previsão das próximas 12 semanas (com faixa de 80%); comparação do erro dos modelos no backtest; e lista das anomalias dos estados filtrados;
- **Dados**: tabela por estado (média, mínimo, máximo, coletas e bandeiras), com download em CSV.

A chave **Corrigir pela inflação (IPCA)**, na barra lateral, converte todos os valores para reais de dezembro de 2025.

Para rodar no seu próprio computador, a partir da raiz do projeto:

```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```

O navegador abre em `http://localhost:8501`.

**Não precisa baixar os dados da ANP:** o dashboard usa um resumo mensal por estado e produto (`dashboard/dados/`, cerca de 120 KB), que fica no repositório. Com somas e contagens, as médias são exatamente as mesmas da base completa. O resumo é atualizado sempre que você roda `python src/main.py`. A aba **Previsões e anomalias** usa outros três arquivos pequenos da mesma pasta (cerca de 430 KB no total), atualizados por `python src/modelagem.py` ou `python src/main.py --ml`; o dashboard não precisa de scikit-learn nem statsmodels.

### Como foi publicado

O dashboard está hospedado gratuitamente no **Streamlit Community Cloud**, a partir da branch `main` deste repositório: cada alteração enviada para a `main` atualiza o site automaticamente. Para publicar uma cópia própria:

1. Acesse <https://share.streamlit.io> e entre com a sua conta do GitHub.
2. Clique em **Create app** (ou **New app**) para publicar um app a partir do GitHub.
3. Preencha: repositório `apcondessa/ANP_analise_dados`, branch `main` e arquivo `dashboard/app.py`.
4. Clique em **Deploy**. Em alguns minutos o dashboard terá um endereço público.

O Streamlit Community Cloud instala as dependências de `dashboard/requirements.txt` automaticamente.

## Banco de dados (PostgreSQL)

Além do fluxo em Python, o projeto tem um fluxo equivalente em **SQL**, na pasta `sql/`:

| Arquivo | O que faz |
|---|---|
| `01_criar_tabelas.sql` | Cria o esquema `anp`, a tabela de *staging* (CSV bruto, tudo como texto), a tabela final `anp.preco_combustivel` (tipos corretos, índices, `ano` e `mes` calculados automaticamente) e funções que convertem datas e valores sem interromper a carga quando um valor é inválido |
| `02_transformar.sql` | Trata a *staging* com as mesmas regras do `src/data_processing.py` (datas, vírgula decimal, textos padronizados, unidade do GNV, descarte de linhas inválidas e de duplicatas) e grava na tabela final |
| `03_consultas_analise.sql` | As análises do projeto em SQL: estatísticas por produto e estado, bandeiras por estado, variação anual (com `LAG`), média por região e razão etanol/gasolina (com `FILTER`) |

**Carga completa** (cria as tabelas, copia os CSVs de `data/raw/` com `COPY` e trata os dados), com as variáveis do `.env.example` definidas:

```bash
python src/carregar_banco.py
```

Resultado esperado: `4,331,306 linhas lidas | 9,124 descartadas ou duplicadas | 4,322,182 linhas em anp.preco_combustivel` (cerca de 2 minutos). São exatamente as mesmas linhas da base tratada em Python.

**Rodar as análises** no `psql`, escolhendo o ano:

```bash
psql -d ANP -v ano=2025 -f sql/03_consultas_analise.sql
```

Os resultados do SQL e do Python foram conferidos com a base completa e são iguais. A única diferença possível é de 1 centavo em valores arredondados: o PostgreSQL arredonda R$ 2,805 para 2,81 e o pandas, para 2,80.

## Notebooks

Os notebooks documentam a exploração original. **O fluxo reproduzível está no `src/`**; os notebooks são material de apoio e têm particularidades do ambiente onde foram criados:

### `Geracao_insights.ipynb`

Exploração dos dados e geração de indicadores: dimensão da base, tipos das variáveis, valores ausentes, produtos disponíveis, anos e meses, estatística descritiva, preços por produto e por estado e quantidade de bandeiras.

Este notebook lê os dados de um banco **PostgreSQL** local (banco `ANP`, tabela `anp.preco_combustivel`), e não diretamente dos CSVs. Para montar o banco, siga a seção [Banco de dados (PostgreSQL)](#banco-de-dados-postgresql). Para executar o notebook é preciso definir as variáveis de ambiente `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST` e `DB_PORT` (veja o modelo em `.env.example`). A senha (`DB_PASSWORD`) é obrigatória e nunca fica escrita no notebook. Execute o notebook a partir da pasta `notebooks/`: a base tratada é salva em `data/processed/dados_anp_tratados.parquet`. **Quem apenas quer reproduzir a base e as análises não precisa de PostgreSQL:** o `src/` faz o mesmo a partir dos CSVs.

### `Series_temporais_ML.ipynb`

Séries temporais com machine learning: como as séries semanais são montadas, os dois métodos de detecção de anomalias e a comparação com eventos reais, o backtest dos modelos de previsão (incluindo o que foi testado e descartado) e a previsão das próximas 12 semanas. Lê a base tratada e o arquivo `data/processed/backtest.parquet`, gerados por `python src/main.py --ml` (se o backtest não existir, o notebook o calcula). Pode ser aberto a partir da raiz do projeto ou da pasta `notebooks/`.

### `Tecnicas_visualizacao.ipynb`

Técnicas de visualização: séries temporais, boxplots, comparações por estado, gráficos de barras e análise da quantidade de bandeiras. Lê o arquivo `data/processed/dados_anp_tratados.parquet`, que é gerado por `python src/main.py`. Para executá-lo, é necessário instalar o Jupyter (`pip install jupyter`) e abrir o notebook a partir da pasta `notebooks/` (os caminhos são relativos a ela).

## Possíveis próximos passos

- criar pipeline ETL/ELT;
- automatizar a atualização dos dados;
- incluir variáveis externas na previsão (preço do petróleo Brent, câmbio e o calendário de mudanças de ICMS), que explicam os degraus de preço que o histórico sozinho não antecipa;
- baixar os dados de 2026 (`python src/download.py --inicio 2026 --fim 2026`) e comparar as previsões com os preços que de fato aconteceram.

## Projeto para portfólio

Este projeto demonstra competências em:

**Python | Pandas | SQL (PostgreSQL: COPY, CTEs, funções de janela, funções PL/pgSQL) | Análise Exploratória | Estatística Descritiva | Séries Temporais | Machine Learning (scikit-learn: Isolation Forest, Gradient Boosting) | Detecção de Anomalias | Previsão com backtest | Data Visualization | Seaborn | Matplotlib | Jupyter Notebook | Dashboard interativo (Streamlit) | Testes automatizados (pytest) | CI com GitHub Actions | Organização de código**

O objetivo da organização em `src/` é separar a lógica reutilizável dos notebooks, tornando o projeto mais próximo de uma estrutura utilizada em projetos profissionais de dados.

## Autoria

**Ana Paula Machado Condessa**, Analista de Dados em formação (Pós-Tech em Data Analytics, FIAP)
[LinkedIn](https://www.linkedin.com/in/anapaulacondessa/) · [GitHub](https://github.com/apcondessa) · [Portfólio](https://apcondessa.github.io/Apcondessa/)

## Licença

O código deste projeto está sob a [licença MIT](LICENSE): pode ser usado, copiado e modificado livremente, desde que o aviso de copyright seja mantido.

Os dados de preços são da **ANP** e foram publicados por ela como dados abertos. Eles não fazem parte da licença MIT: ao usá-los, cite a fonte (ANP, *Série histórica de preços de combustíveis*).

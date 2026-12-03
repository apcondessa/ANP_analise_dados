"""Previsão do preço semanal de combustíveis (Brasil e estados) para as próximas semanas.

Três modelos, do mais simples ao mais sofisticado, todos sobre o logaritmo do
preço (assim os erros são proporcionais, em %):

- ``ingenuo``: repete o último preço (passeio aleatório). Parece simples
  demais, mas é a referência que qualquer modelo precisa vencer: preço de
  combustível muda em degraus difíceis de antecipar.
- ``ets``: suavização exponencial com tendência amortecida (Holt), um modelo
  estatístico clássico ajustado em cada série separadamente.
- ``gradient_boosting``: modelo de machine learning global
  (``HistGradientBoostingRegressor``), treinado com todas as séries de todos os
  produtos ao mesmo tempo. Prevê a variação do preço até ``h`` semanas à
  frente a partir das variações recentes, da volatilidade, do movimento do
  preço no Brasil e da diferença do estado em relação a ele (estados muito
  acima ou abaixo da média nacional tendem a voltar para perto dela).
  Árvores rasas, regularização e peso maior para semanas recentes evitam que
  ele "decore" o regime de 2021–2022; variáveis de sazonalidade foram
  testadas e pioraram o resultado (com só 5 anos, o modelo associava a época
  do ano aos choques de 2022).
- ``combinado``: média (geométrica) do ingênuo e do gradient boosting. Combinar
  modelos costuma reduzir o erro, porque os erros de um compensam os do outro.

**Validação (backtest).** O desempenho é medido como numa situação real:
em várias datas do passado (``origens``), cada modelo só enxerga os dados até
aquela data e prevê as ``HORIZONTE`` semanas seguintes, que são comparadas com
o que de fato aconteceu. O erro é o MAPE (erro percentual absoluto médio).

**Intervalos.** O intervalo de 80% de cada previsão vem dos próprios erros do
backtest (quantis de 10% e 90% por produto, modelo e horizonte). Ele reflete a
incerteza do período de validação: choques fora do comum (como o corte do ICMS
em 2022) podem ficar fora do intervalo.
"""
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from src.series_temporais import BRASIL

HORIZONTE = 12  # semanas à frente (cerca de 3 meses)
SEMANAS_BACKTEST = 104  # período de validação: os últimos 2 anos
PASSO_BACKTEST = 4  # uma origem a cada 4 semanas
JANELA_ETS = 104  # o ETS é ajustado nos últimos 2 anos de cada série
QUANTIS = (0.10, 0.90)  # intervalo de 80%
MODELOS = ("ingenuo", "ets", "gradient_boosting", "combinado")
NOMES_MODELOS = {
    "ingenuo": "Ingênuo (último preço)",
    "ets": "ETS (tendência amortecida)",
    "gradient_boosting": "Gradient Boosting (ML)",
    "combinado": "Combinado (ingênuo + ML)",
}
SEMENTE = 42
LAGS = 4
MEIA_VIDA_PESOS = 52  # semanas: um exemplo de 1 ano atrás pesa metade de um recente

CARACTERISTICAS = [
    *[f"r1_lag{i}" for i in range(LAGS)],
    "r4", "volatilidade8", "desvio_media12",
    "dif_brasil", "dif_brasil_var4", "brasil_r1", "brasil_r4",
    "eh_brasil", "produto_cod", "h",
]


# --------------------------------------------------------------------------- preparação
def _log_precos(series: pd.DataFrame) -> pd.DataFrame:
    """Tabela larga: uma coluna por série (produto, escopo), log do preço, lacunas preenchidas."""
    largo = series.pivot_table(
        index="semana", columns=["produto", "escopo"], values="preco", dropna=False
    ).sort_index()
    return np.log(largo).ffill()  # lacunas internas longas (raras): repete o último preço


def _painel(log_precos: pd.DataFrame) -> pd.DataFrame:
    """Características de cada série em cada semana ``t`` (só usam dados até ``t``)."""
    produtos = sorted({p for p, _ in log_precos.columns})
    codigo = {p: i for i, p in enumerate(produtos)}
    r1 = log_precos.diff()
    brasil = {p: log_precos[(p, BRASIL)] for p in produtos if (p, BRASIL) in log_precos}

    partes = []
    for produto, escopo in log_precos.columns:
        lp = log_precos[(produto, escopo)]
        r = r1[(produto, escopo)]
        lp_br = brasil.get(produto, lp)
        dif = lp - lp_br
        tabela = pd.DataFrame(
            {
                **{f"r1_lag{i}": r.shift(i) for i in range(LAGS)},
                "r4": lp.diff(4),
                "volatilidade8": r.rolling(8).std(),
                "desvio_media12": lp - lp.rolling(12).mean(),
                "dif_brasil": dif,
                "dif_brasil_var4": dif.diff(4),
                "brasil_r1": lp_br.diff(),
                "brasil_r4": lp_br.diff(4),
                "eh_brasil": float(escopo == BRASIL),
                "produto_cod": codigo[produto],
                "log_preco": lp,
            },
            index=log_precos.index,
        )
        tabela["produto"] = produto
        tabela["escopo"] = escopo
        partes.append(tabela.reset_index())
    return pd.concat(partes, ignore_index=True)


def _exemplos_treino(painel: pd.DataFrame, ate: pd.Timestamp) -> pd.DataFrame:
    """Exemplos (t, h) com alvo conhecido até a semana ``ate`` (sem olhar o futuro)."""
    painel = painel.sort_values(["produto", "escopo", "semana"])
    grupos = painel.groupby(["produto", "escopo"], sort=False)["log_preco"]
    partes = []
    for h in range(1, HORIZONTE + 1):
        alvo = grupos.shift(-h) - painel["log_preco"]
        semana_alvo = painel["semana"] + pd.Timedelta(weeks=h)
        exemplos = painel.assign(h=h, alvo=alvo)[semana_alvo <= ate]
        partes.append(exemplos)
    treino = pd.concat(partes, ignore_index=True)
    return treino.dropna(subset=[*CARACTERISTICAS, "alvo"])


# --------------------------------------------------------------------------- modelos
def _treinar_gradient_boosting(
    treino: pd.DataFrame, origem: pd.Timestamp
) -> HistGradientBoostingRegressor:
    modelo = HistGradientBoostingRegressor(
        loss="absolute_error",
        learning_rate=0.03,
        max_iter=80,
        max_depth=3,
        min_samples_leaf=200,
        l2_regularization=5.0,
        categorical_features=[CARACTERISTICAS.index("produto_cod")],
        random_state=SEMENTE,
    )
    idade_semanas = (origem - treino["semana"]).dt.days / 7
    pesos = 0.5 ** (idade_semanas / MEIA_VIDA_PESOS)
    return modelo.fit(treino[CARACTERISTICAS], treino["alvo"], sample_weight=pesos)


def _prever_gradient_boosting(modelo, painel: pd.DataFrame, origem: pd.Timestamp) -> pd.DataFrame:
    atual = painel[painel["semana"] == origem]
    linhas = pd.concat([atual.assign(h=h) for h in range(1, HORIZONTE + 1)], ignore_index=True)
    linhas = linhas.dropna(subset=CARACTERISTICAS)
    linhas["log_previsto"] = linhas["log_preco"] + modelo.predict(linhas[CARACTERISTICAS])
    return linhas[["produto", "escopo", "h", "log_previsto"]].assign(modelo="gradient_boosting")


def _prever_ets(historico: np.ndarray) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ajuste = ExponentialSmoothing(
            historico[-JANELA_ETS:], trend="add", damped_trend=True,
            initialization_method="estimated",
        ).fit()
    return np.asarray(ajuste.forecast(HORIZONTE))


def _prever_locais(log_precos: pd.DataFrame, origem: pd.Timestamp) -> pd.DataFrame:
    """Ingênuo e ETS, série por série, usando os dados até ``origem``."""
    passado = log_precos.loc[:origem]
    partes = []
    hs = np.arange(1, HORIZONTE + 1)
    for (produto, escopo), serie in passado.items():
        historico = serie.dropna().to_numpy()
        if len(historico) < 52:
            continue
        for modelo, previsto in (
            ("ingenuo", np.repeat(historico[-1], HORIZONTE)),
            ("ets", _prever_ets(historico)),
        ):
            partes.append(
                pd.DataFrame(
                    {"produto": produto, "escopo": escopo, "h": hs,
                     "log_previsto": previsto, "modelo": modelo}
                )
            )
    return pd.concat(partes, ignore_index=True)


def prever_na_origem(
    log_precos: pd.DataFrame, painel: pd.DataFrame, origem: pd.Timestamp
) -> pd.DataFrame:
    """Previsões dos três modelos para as ``HORIZONTE`` semanas seguintes a ``origem``."""
    modelo_gb = _treinar_gradient_boosting(_exemplos_treino(painel, origem), origem)
    locais = _prever_locais(log_precos, origem)
    gb = _prever_gradient_boosting(modelo_gb, painel, origem)
    chaves = ["produto", "escopo", "h"]
    combinado = (
        pd.concat([locais[locais["modelo"] == "ingenuo"], gb])
        .groupby(chaves, as_index=False)["log_previsto"]
        .agg(["mean", "size"])
        .query("size == 2")
        .drop(columns="size")
        .rename(columns={"mean": "log_previsto"})
        .assign(modelo="combinado")
    )
    previsoes = pd.concat([locais, gb, combinado], ignore_index=True)
    previsoes["origem"] = origem
    previsoes["semana"] = origem + pd.to_timedelta(previsoes["h"] * 7, unit="D")
    previsoes["previsto"] = np.exp(previsoes["log_previsto"])
    return previsoes.drop(columns="log_previsto")


# --------------------------------------------------------------------------- backtest
def origens_backtest(semanas: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """Datas de corte do backtest: a cada ``PASSO_BACKTEST`` semanas nos últimos 2 anos."""
    ultima_origem = len(semanas) - 1 - HORIZONTE
    primeira = max(ultima_origem - SEMANAS_BACKTEST + HORIZONTE, 52)
    return [semanas[i] for i in range(ultima_origem, primeira - 1, -PASSO_BACKTEST)][::-1]


def backtest(series: pd.DataFrame, verbose: bool = False) -> pd.DataFrame:
    """Previsões feitas em cada origem do passado, lado a lado com o preço real."""
    log_precos = _log_precos(series)
    painel = _painel(log_precos)
    reais = series[["produto", "escopo", "semana", "preco"]].rename(columns={"preco": "real"})
    partes = []
    origens = origens_backtest(log_precos.index)
    for i, origem in enumerate(origens, start=1):
        if verbose:
            print(f"  backtest {i}/{len(origens)}: origem {origem:%d/%m/%Y}")
        partes.append(prever_na_origem(log_precos, painel, origem))
    resultado = pd.concat(partes, ignore_index=True).merge(
        reais, on=["produto", "escopo", "semana"], how="left"
    )
    resultado = resultado.dropna(subset=["real"])
    resultado["erro_pct"] = (resultado["previsto"] / resultado["real"] - 1) * 100
    return resultado


def metricas(resultado_backtest: pd.DataFrame, por: list[str] | None = None) -> pd.DataFrame:
    """MAPE (%) e viés (%) por modelo e pelos agrupamentos de ``por``.

    ``ganho_vs_ingenuo`` mostra quanto o modelo reduz o erro em relação ao
    modelo ingênuo (positivo = melhor que repetir o último preço).
    """
    por = por or ["produto"]
    tabela = (
        resultado_backtest.assign(erro_abs=resultado_backtest["erro_pct"].abs())
        .groupby([*por, "modelo"])
        .agg(mape=("erro_abs", "mean"), vies=("erro_pct", "mean"), previsoes=("erro_pct", "size"))
        .reset_index()
    )
    ingenuo = tabela[tabela["modelo"] == "ingenuo"].set_index(por)["mape"]
    referencia = tabela.set_index(por).index.map(ingenuo)
    tabela["ganho_vs_ingenuo"] = (1 - tabela["mape"] / np.asarray(referencia)) * 100
    return tabela


def melhor_modelo(resultado_backtest: pd.DataFrame) -> pd.Series:
    """Modelo com menor MAPE no backtest, por produto."""
    tabela = metricas(resultado_backtest, ["produto"])
    return tabela.loc[tabela.groupby("produto")["mape"].idxmin()].set_index("produto")["modelo"]


def _quantis_erro(resultado_backtest: pd.DataFrame) -> pd.DataFrame:
    log_erro = np.log(resultado_backtest["real"] / resultado_backtest["previsto"])
    return (
        resultado_backtest.assign(log_erro=log_erro)
        .groupby(["produto", "modelo", "h"])["log_erro"]
        .quantile(list(QUANTIS))
        .unstack()
        .set_axis(["q_inferior", "q_superior"], axis=1)
        .reset_index()
    )


# --------------------------------------------------------------------------- previsão final
def prever_futuro(
    series: pd.DataFrame, resultado_backtest: pd.DataFrame
) -> pd.DataFrame:
    """Previsões a partir da última semana da base, com intervalo de 80% e o melhor modelo."""
    log_precos = _log_precos(series)
    painel = _painel(log_precos)
    origem = log_precos.index.max()
    previsoes = prever_na_origem(log_precos, painel, origem)
    previsoes = previsoes.merge(
        _quantis_erro(resultado_backtest), on=["produto", "modelo", "h"], how="left"
    )
    previsoes["limite_inferior"] = previsoes["previsto"] * np.exp(previsoes["q_inferior"])
    previsoes["limite_superior"] = previsoes["previsto"] * np.exp(previsoes["q_superior"])
    melhores = melhor_modelo(resultado_backtest)
    previsoes["melhor_modelo"] = previsoes["modelo"] == previsoes["produto"].map(melhores)
    colunas = [
        "produto", "escopo", "modelo", "melhor_modelo", "origem", "h", "semana",
        "previsto", "limite_inferior", "limite_superior",
    ]
    return previsoes[colunas].sort_values(["produto", "escopo", "modelo", "h"]).reset_index(
        drop=True
    )

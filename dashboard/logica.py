"""Cálculos do dashboard, separados da interface para poderem ser testados.

Trabalha com o resumo mensal gerado por src/dashboard_dados.py: cada linha tem a
soma dos preços e o número de coletas de um mês, estado e produto. A média de
qualquer recorte é soma / coletas, o que dá exatamente a mesma média da base
completa.
"""
import os
from pathlib import Path

import pandas as pd

PASTA_PADRAO = Path(__file__).resolve().parent / "dados"

PRODUTOS = {
    "GASOLINA": "Gasolina Comum",
    "GASOLINA ADITIVADA": "Gasolina Aditivada",
    "ETANOL": "Etanol",
    "DIESEL": "Diesel",
    "DIESEL S10": "Diesel S10",
    "GNV": "GNV",
}
UNIDADES = {"GNV": "R$/m³"}
UNIDADE_PADRAO = "R$/litro"
REGIOES = {"N": "Norte", "NE": "Nordeste", "CO": "Centro-Oeste", "SE": "Sudeste", "S": "Sul"}
LIMITE_ETANOL_GASOLINA = 0.70


def unidade(produto: str) -> str:
    return UNIDADES.get(produto, UNIDADE_PADRAO)


def pasta_dados() -> Path:
    """Pasta dos dados resumidos; pode ser trocada pela variável ANP_DASHBOARD_DADOS."""
    return Path(os.getenv("ANP_DASHBOARD_DADOS", PASTA_PADRAO))


def carregar_precos(pasta: Path | None = None) -> pd.DataFrame:
    return pd.read_parquet(Path(pasta or pasta_dados()) / "precos_mensais.parquet")


def carregar_bandeiras(pasta: Path | None = None) -> pd.DataFrame:
    return pd.read_parquet(Path(pasta or pasta_dados()) / "bandeiras_por_estado_ano.parquet")


def filtrar(
    precos: pd.DataFrame,
    produtos: list[str] | None = None,
    estados: list[str] | None = None,
    inicio: pd.Timestamp | None = None,
    fim: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Filtra o resumo mensal. ``None`` em um filtro significa "todos"."""
    filtro = pd.Series(True, index=precos.index)
    if produtos is not None:
        filtro &= precos["produto"].isin(produtos)
    if estados is not None:
        filtro &= precos["estado"].isin(estados)
    if inicio is not None:
        filtro &= precos["mes"] >= inicio
    if fim is not None:
        filtro &= precos["mes"] <= fim
    return precos[filtro]


def media_por(dados: pd.DataFrame, colunas: list[str]) -> pd.DataFrame:
    """Média exata (soma / coletas), mínimo, máximo e coletas por grupo."""
    resultado = (
        dados.groupby(colunas, observed=True)
        .agg(soma=("soma", "sum"), coletas=("coletas", "sum"),
             minimo=("minimo", "min"), maximo=("maximo", "max"))
        .reset_index()
    )
    resultado["media"] = resultado["soma"] / resultado["coletas"]
    return resultado.drop(columns="soma")


def serie_mensal(dados: pd.DataFrame, agrupar_por: str | None = None) -> pd.DataFrame:
    """Preço médio por mês, para o conjunto todo ou separado por região/estado.

    A coluna ``grupo`` traz o nome da linha do gráfico ("Selecionados",
    o nome da região ou a sigla do estado).
    """
    if agrupar_por is None:
        serie = media_por(dados, ["mes"])
        serie["grupo"] = "Selecionados"
    else:
        serie = media_por(dados, ["mes", agrupar_por])
        serie["grupo"] = serie[agrupar_por]
        if agrupar_por == "regiao":
            serie["grupo"] = serie["grupo"].map(REGIOES).fillna(serie["grupo"])
    return serie[["mes", "grupo", "media", "coletas"]]


def indicadores(dados: pd.DataFrame) -> dict:
    """Números de destaque do recorte filtrado (um único produto)."""
    if dados.empty:
        return {}
    mensal = media_por(dados, ["mes"]).sort_values("mes")
    por_estado = media_por(dados, ["estado"]).sort_values("media")
    primeiro, ultimo = mensal.iloc[0], mensal.iloc[-1]
    return {
        "media": dados["soma"].sum() / dados["coletas"].sum(),
        "coletas": int(dados["coletas"].sum()),
        "mes_inicial": primeiro["mes"],
        "mes_final": ultimo["mes"],
        "media_inicial": primeiro["media"],
        "media_final": ultimo["media"],
        "variacao_pct": (ultimo["media"] / primeiro["media"] - 1) * 100,
        "mais_barato": (por_estado.iloc[0]["estado"], por_estado.iloc[0]["media"]),
        "mais_caro": (por_estado.iloc[-1]["estado"], por_estado.iloc[-1]["media"]),
    }


def razao_etanol_gasolina(dados: pd.DataFrame) -> pd.DataFrame:
    """Etanol / gasolina comum por estado no recorte (que deve incluir os dois produtos)."""
    medias = (
        media_por(dados[dados["produto"].isin(["ETANOL", "GASOLINA"])], ["estado", "produto"])
        .pivot(index="estado", columns="produto", values="media")
        .dropna()
    )
    if medias.empty:
        return pd.DataFrame(columns=["estado", "etanol", "gasolina", "razao", "compensa"])
    resultado = pd.DataFrame(
        {"etanol": medias["ETANOL"], "gasolina": medias["GASOLINA"]}
    ).reset_index()
    resultado["razao"] = resultado["etanol"] / resultado["gasolina"]
    resultado["compensa"] = resultado["razao"] < LIMITE_ETANOL_GASOLINA
    return resultado.sort_values("razao").reset_index(drop=True)


def tabela_estados(dados: pd.DataFrame, bandeiras: pd.DataFrame, anos: list[int]) -> pd.DataFrame:
    """Tabela por estado: média, mínimo, máximo, coletas e bandeiras (no último ano)."""
    tabela = media_por(dados, ["regiao", "estado"])
    ultimo_ano = max(anos)
    qtd = bandeiras[bandeiras["ano"] == ultimo_ano][["estado", "quantidade_bandeiras"]]
    tabela = tabela.merge(qtd, on="estado", how="left")
    tabela["regiao"] = tabela["regiao"].map(REGIOES).fillna(tabela["regiao"])
    return (
        tabela[["estado", "regiao", "media", "minimo", "maximo", "coletas", "quantidade_bandeiras"]]
        .rename(columns={"quantidade_bandeiras": f"bandeiras_{ultimo_ano}"})
        .sort_values("media", ascending=False)
        .reset_index(drop=True)
    )


def tem_ipca(precos: pd.DataFrame) -> bool:
    """Indica se o resumo traz o fator de correção pelo IPCA."""
    return "fator_ipca" in precos.columns and precos["fator_ipca"].notna().all()


def mes_base_ipca(precos: pd.DataFrame) -> pd.Timestamp:
    """Mês de referência dos valores reais (o mês em que o fator vale 1)."""
    return pd.Timestamp(precos.loc[precos["fator_ipca"].sub(1).abs() < 1e-12, "mes"].max())


def em_reais_corrigidos(precos: pd.DataFrame) -> pd.DataFrame:
    """Converte soma, mínimo e máximo para reais do mês de referência do IPCA.

    O fator é o mesmo para todas as coletas de um mês, então soma x fator dá
    exatamente a soma dos preços corrigidos.
    """
    if not tem_ipca(precos):
        raise ValueError("O resumo não tem a coluna fator_ipca. Rode `python src/main.py`.")
    corrigido = precos.copy()
    for coluna in ["soma", "minimo", "maximo"]:
        corrigido[coluna] = corrigido[coluna] * corrigido["fator_ipca"]
    return corrigido


# --------------------------------------------------------------------------- séries temporais
# Arquivos gerados por `python src/modelagem.py` (anomalias e previsões semanais)
ARQUIVOS_MODELAGEM = {
    "series": "series_semanais.parquet",
    "previsoes": "previsoes_semanais.parquet",
    "metricas": "metricas_backtest.parquet",
}
BRASIL = "BR"
NOMES_MODELOS = {
    "ingenuo": "Ingênuo (último preço)",
    "ets": "ETS (tendência amortecida)",
    "gradient_boosting": "Gradient Boosting (ML)",
    "combinado": "Combinado (ingênuo + ML)",
}


def tem_modelagem(pasta: Path | None = None) -> bool:
    pasta = Path(pasta or pasta_dados())
    return all((pasta / nome).exists() for nome in ARQUIVOS_MODELAGEM.values())


def carregar_modelagem(pasta: Path | None = None) -> dict[str, pd.DataFrame]:
    """Séries semanais (com anomalias), previsões e métricas do backtest."""
    pasta = Path(pasta or pasta_dados())
    dados = {}
    for chave, nome in ARQUIVOS_MODELAGEM.items():
        tabela = pd.read_parquet(pasta / nome)
        for coluna in tabela.select_dtypes("category").columns:
            tabela[coluna] = tabela[coluna].astype(str).replace({"None": None, "nan": None})
        dados[chave] = tabela
    return dados


def escopos_disponiveis(series: pd.DataFrame, produto: str) -> list[str]:
    """Brasil primeiro, depois os estados que têm série semanal para o produto."""
    escopos = set(series.loc[series["produto"] == produto, "escopo"])
    return [BRASIL] * (BRASIL in escopos) + sorted(escopos - {BRASIL})


def melhor_modelo(previsoes: pd.DataFrame, produto: str) -> str:
    marcados = previsoes[(previsoes["produto"] == produto) & previsoes["melhor_modelo"]]
    return str(marcados["modelo"].iloc[0]) if not marcados.empty else "ingenuo"


def serie_e_previsao(
    dados: dict[str, pd.DataFrame],
    produto: str,
    escopo: str,
    modelo: str,
    inicio: pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Histórico semanal (a partir de ``inicio``) e previsão do modelo escolhido."""
    series, previsoes = dados["series"], dados["previsoes"]
    historico = series[(series["produto"] == produto) & (series["escopo"] == escopo)]
    if inicio is not None:
        historico = historico[historico["semana"] >= inicio]
    previsao = previsoes[
        (previsoes["produto"] == produto)
        & (previsoes["escopo"] == escopo)
        & (previsoes["modelo"] == modelo)
    ].sort_values("h")
    return historico.sort_values("semana").reset_index(drop=True), previsao.reset_index(drop=True)


def comparacao_modelos(
    metricas: pd.DataFrame, produto: str, escopo: str | None = None
) -> pd.DataFrame:
    """Erro médio (MAPE) de cada modelo no backtest, e o ganho sobre o ingênuo.

    Com ``escopo``, usa só aquela série; sem ele, todas as séries do produto.
    Cada linha das métricas tem o mesmo número de previsões por horizonte, então
    a média ponderada pelo número de previsões é o MAPE de todas as previsões juntas.
    """
    recorte = metricas[metricas["produto"] == produto]
    if escopo is not None:
        recorte = recorte[recorte["escopo"] == escopo]
    tabela = (
        recorte.assign(soma=recorte["mape"] * recorte["previsoes"])
        .groupby("modelo", as_index=False)
        .agg(soma=("soma", "sum"), previsoes=("previsoes", "sum"))
    )
    tabela["mape"] = tabela["soma"] / tabela["previsoes"]
    referencia = tabela.loc[tabela["modelo"] == "ingenuo", "mape"]
    referencia = referencia.iloc[0] if not referencia.empty else float("nan")
    tabela["ganho_vs_ingenuo"] = (1 - tabela["mape"] / referencia) * 100
    tabela["nome"] = tabela["modelo"].map(NOMES_MODELOS).fillna(tabela["modelo"])
    return tabela[["modelo", "nome", "mape", "ganho_vs_ingenuo", "previsoes"]].sort_values(
        "mape"
    ).reset_index(drop=True)


def lista_anomalias(
    series: pd.DataFrame,
    produto: str,
    escopos: list[str] | None = None,
    inicio: pd.Timestamp | None = None,
    fim: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Semanas anômalas do produto, mais recentes primeiro."""
    filtro = (series["produto"] == produto) & series["anomalia"]
    if escopos is not None:
        filtro &= series["escopo"].isin(escopos)
    if inicio is not None:
        filtro &= series["semana"] >= inicio
    if fim is not None:
        filtro &= series["semana"] <= fim
    colunas = ["semana", "escopo", "preco", "variacao_semanal", "tipo", "abrangencia"]
    return (
        series.loc[filtro, colunas]
        .sort_values(["semana", "escopo"], ascending=[False, True])
        .reset_index(drop=True)
    )

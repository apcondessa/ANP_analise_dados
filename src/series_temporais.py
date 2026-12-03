"""Séries temporais semanais de preço médio, por produto, no Brasil e em cada estado.

Cada série é o preço médio semanal de um produto em um "escopo": o Brasil
inteiro (``BR``) ou um estado (sigla da UF). A semana começa na segunda-feira.

Regras de qualidade:

- Uma semana com poucas coletas tem média pouco confiável e vira lacuna
  (``preco`` = NaN). O limite é relativo para o Brasil (menos de 20% da
  mediana de coletas da série, como na semana de 19/09/2022, que teve só 3
  coletas) e absoluto para os estados (``MIN_COLETAS_SEMANA``).
- Só entram estados com histórico suficiente: pelo menos ``MIN_SEMANAS``
  semanas válidas e mediana de ``MIN_COLETAS_MEDIANA`` coletas por semana.
  Assim ficam de fora, por exemplo, o GNV de estados com 1 coleta no ano.
- Lacunas curtas (até ``MAX_LACUNA`` semanas) são preenchidas por interpolação
  linear, para os modelos terem uma série contínua. A coluna ``imputado``
  marca essas semanas, que nunca são tratadas como anomalia.
"""
import numpy as np
import pandas as pd

BRASIL = "BR"
MIN_COLETAS_SEMANA = 5
FRACAO_MIN_BRASIL = 0.20
MIN_SEMANAS = 200
MIN_COLETAS_MEDIANA = 10
MAX_LACUNA = 4

COLUNAS = ["produto", "escopo", "regiao", "semana", "preco", "coletas", "imputado"]


def _media_semanal(df: pd.DataFrame, chaves: list[str]) -> pd.DataFrame:
    return (
        df.assign(semana=df["data_coleta"].dt.to_period("W-SUN").dt.start_time)
        .groupby([*chaves, "semana"], observed=True)["valor_venda"]
        .agg(preco="mean", coletas="size")
        .reset_index()
    )


def _completar_semanas(serie: pd.DataFrame, semanas: pd.DatetimeIndex) -> pd.DataFrame:
    """Reindexa uma série para todas as semanas do período e interpola lacunas curtas."""
    serie = serie.set_index("semana").reindex(semanas)
    serie.index.name = "semana"
    serie["coletas"] = serie["coletas"].fillna(0).astype("int32")
    faltando = serie["preco"].isna()
    serie["preco"] = serie["preco"].interpolate(limit=MAX_LACUNA, limit_area="inside")
    serie["imputado"] = faltando & serie["preco"].notna()
    return serie.reset_index()


def montar_series_semanais(df: pd.DataFrame) -> pd.DataFrame:
    """Monta as séries semanais (Brasil e estados) a partir da base tratada.

    Retorna uma tabela longa com as colunas de ``COLUNAS``. Semanas sem dado
    confiável que não puderam ser interpoladas ficam com ``preco`` NaN.
    """
    semanas = pd.date_range(
        df["data_coleta"].min().to_period("W-SUN").start_time,
        df["data_coleta"].max().to_period("W-SUN").start_time,
        freq="W-MON",
    )
    regiao_do_estado = (
        df[["estado", "regiao"]].drop_duplicates().astype(str).set_index("estado")["regiao"]
    )

    brasil = _media_semanal(df, ["produto"])
    brasil["escopo"] = BRASIL
    limite = brasil.groupby("produto", observed=True)["coletas"].transform("median")
    brasil.loc[brasil["coletas"] < FRACAO_MIN_BRASIL * limite, "preco"] = np.nan

    estados = _media_semanal(df, ["produto", "estado"]).rename(columns={"estado": "escopo"})
    estados.loc[estados["coletas"] < MIN_COLETAS_SEMANA, "preco"] = np.nan

    partes = []
    for (produto, escopo), serie in pd.concat([brasil, estados]).groupby(
        ["produto", "escopo"], observed=True
    ):
        validas = serie["preco"].notna()
        if escopo != BRASIL and (
            validas.sum() < MIN_SEMANAS
            or serie.loc[validas, "coletas"].median() < MIN_COLETAS_MEDIANA
        ):
            continue
        completa = _completar_semanas(serie[["semana", "preco", "coletas"]], semanas)
        completa["produto"] = str(produto)
        completa["escopo"] = str(escopo)
        completa["regiao"] = regiao_do_estado.get(str(escopo), BRASIL)
        partes.append(completa)

    series = pd.concat(partes, ignore_index=True)[COLUNAS]
    return series.sort_values(["produto", "escopo", "semana"]).reset_index(drop=True)


def resumo_cobertura(series: pd.DataFrame) -> pd.DataFrame:
    """Quantas séries de estados entraram por produto (além da série do Brasil)."""
    estados = series[series["escopo"] != BRASIL]
    return (
        estados.groupby("produto")["escopo"].nunique().rename("estados").reset_index()
    )

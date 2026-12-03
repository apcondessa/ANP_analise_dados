"""Detecção de anomalias nas séries semanais de preço (veja ``series_temporais``).

Uma semana é anômala quando dois métodos concordam:

1. **Estatístico (z-score robusto).** Compara a variação da semana com as
   variações das ``JANELA`` semanas anteriores, usando mediana e MAD (desvio
   absoluto mediano), que não são distorcidos pelos próprios picos. Também
   mede o "descolamento": o quanto o preço do estado se afastou da sua
   diferença habitual em relação ao preço do Brasil. Passa do limite quando
   ``|z| > LIMITE_Z`` em qualquer das duas medidas.
2. **Machine learning (Isolation Forest).** Um modelo não supervisionado, por
   produto, olha várias características juntas (variação de 1 e 4 semanas e
   os dois z-scores) e separa as combinações mais raras (``CONTAMINACAO``).

O z-score encontra as candidatas; o Isolation Forest confirma só as mais
extremas. Usar os dois reduz alarmes falsos em estados com preços mais ruidosos.

Cada anomalia recebe um ``tipo`` (alta brusca, queda brusca ou descolamento do
Brasil) e uma ``abrangencia``: ``nacional`` quando pelo menos ``FRACAO_NACIONAL``
dos estados do mesmo produto passaram do limite na mesma semana (um choque que
atingiu o país, como um reajuste da Petrobras ou uma mudança de imposto), ou
``local``.

Só usa informação do passado de cada semana (janelas deslocadas), como um
alerta funcionaria na prática. Semanas interpoladas não são avaliadas.
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from src.series_temporais import BRASIL

JANELA = 26  # semanas (cerca de 6 meses)
MIN_PERIODOS = 12
LIMITE_Z = 4.0
# Pisos do desvio: evitam z enormes em períodos de preço quase parado
PISO_VARIACAO = 0.004  # 0,4% por semana
PISO_DESCOLAMENTO = 0.01  # 1 ponto percentual de diferença em relação ao Brasil
FRACAO_NACIONAL = 0.30  # fração de estados com variação fora do padrão na mesma semana
CONTAMINACAO = 0.01  # fração de semanas que o Isolation Forest isola
SEMENTE = 42

COLUNAS_SAIDA = [
    "variacao_semanal", "z_variacao", "z_descolamento", "score_ml",
    "anomalia_estatistica", "anomalia_ml", "anomalia", "tipo", "abrangencia",
]


def z_robusto(serie: pd.Series, piso: float, janela: int = JANELA) -> pd.Series:
    """z-score de cada ponto em relação às ``janela`` semanas anteriores (mediana e MAD)."""
    mediana = serie.rolling(janela, min_periods=MIN_PERIODOS).median()
    mad = (serie - mediana).abs().rolling(janela, min_periods=MIN_PERIODOS).median()
    desvio = np.maximum(1.4826 * mad.shift(1), piso)  # 1,4826 x MAD ~ desvio-padrão
    return (serie - mediana.shift(1)) / desvio


def _caracteristicas(series: pd.DataFrame) -> pd.DataFrame:
    df = series.sort_values(["produto", "escopo", "semana"]).copy()
    df["log_preco"] = np.log(df["preco"])
    grupos = df.groupby(["produto", "escopo"], sort=False)
    df["r1"] = grupos["log_preco"].diff()
    df["r4"] = grupos["log_preco"].diff(4)
    df["z_variacao"] = grupos["r1"].transform(lambda x: z_robusto(x, PISO_VARIACAO))

    brasil = df.loc[df["escopo"] == BRASIL, ["produto", "semana", "log_preco"]]
    df = df.merge(
        brasil.rename(columns={"log_preco": "log_brasil"}), on=["produto", "semana"], how="left"
    )
    df["diferenca_brasil"] = df["log_preco"] - df["log_brasil"]
    df["z_descolamento"] = df.groupby(["produto", "escopo"], sort=False)[
        "diferenca_brasil"
    ].transform(lambda x: z_robusto(x, PISO_DESCOLAMENTO))
    df.loc[df["escopo"] == BRASIL, "z_descolamento"] = 0.0

    anterior_imputado = (
        df.groupby(["produto", "escopo"], sort=False)["imputado"].shift(1).fillna(False)
    )
    df["avaliavel"] = (
        df[["z_variacao", "z_descolamento", "r4"]].notna().all(axis=1)
        & ~df["imputado"]
        & ~anterior_imputado.astype(bool)
    )
    return df


def _isolation_forest(df: pd.DataFrame) -> pd.DataFrame:
    df["score_ml"] = np.nan
    df["anomalia_ml"] = False
    for _, grupo in df[df["avaliavel"]].groupby("produto"):
        x = np.column_stack(
            [
                grupo["r1"], grupo["r4"],
                grupo["z_variacao"].clip(-15, 15), grupo["z_descolamento"].clip(-15, 15),
            ]
        )
        modelo = IsolationForest(
            n_estimators=300, contamination=CONTAMINACAO, random_state=SEMENTE
        ).fit(x)
        df.loc[grupo.index, "score_ml"] = -modelo.score_samples(x)  # maior = mais anômalo
        df.loc[grupo.index, "anomalia_ml"] = modelo.predict(x) == -1
    return df


def _classificar(df: pd.DataFrame) -> pd.DataFrame:
    descolou = df["z_descolamento"].abs() > LIMITE_Z
    df["tipo"] = np.select(
        [
            ~df["anomalia"],
            df["z_variacao"].abs() > LIMITE_Z,
            descolou & (df["z_descolamento"] > 0),
            descolou,
        ],
        [None, None, "descolamento (acima do Brasil)", "descolamento (abaixo do Brasil)"],
        default=None,
    )
    alta = df["anomalia"] & df["tipo"].isna() & (df["r1"] > 0)
    queda = df["anomalia"] & df["tipo"].isna() & (df["r1"] <= 0)
    df.loc[alta, "tipo"] = "alta brusca"
    df.loc[queda, "tipo"] = "queda brusca"

    estados = df[df["escopo"] != BRASIL]
    fracao = (
        (estados["z_variacao"].abs() > LIMITE_Z)
        .groupby([estados["produto"], estados["semana"]])
        .mean()
        .rename("fracao_estados")
        .reset_index()
    )
    choque = fracao.loc[fracao["fracao_estados"] >= FRACAO_NACIONAL, ["produto", "semana"]]
    df = df.merge(choque.assign(nacional=True), on=["produto", "semana"], how="left")
    df["abrangencia"] = np.where(
        df["anomalia"], np.where(df["nacional"].eq(True), "nacional", "local"), None
    )
    return df.drop(columns="nacional")


def detectar_anomalias(series: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta às séries semanais as medidas e a classificação de anomalias.

    Colunas novas: ``COLUNAS_SAIDA``. ``variacao_semanal`` é a variação do preço
    em relação à semana anterior, em %.
    """
    df = _caracteristicas(series)
    z_maximo = df[["z_variacao", "z_descolamento"]].abs().max(axis=1)
    df["anomalia_estatistica"] = df["avaliavel"] & (z_maximo > LIMITE_Z)
    df = _isolation_forest(df)
    df["anomalia"] = df["anomalia_estatistica"] & df["anomalia_ml"]
    df = _classificar(df)
    df["variacao_semanal"] = np.expm1(df["r1"]) * 100
    colunas = [c for c in series.columns] + COLUNAS_SAIDA
    return df[colunas].sort_values(["produto", "escopo", "semana"]).reset_index(drop=True)


def resumo_anomalias(anomalias: pd.DataFrame) -> pd.DataFrame:
    """Lista das anomalias, da mais extrema para a menos extrema (pelo score do ML)."""
    return (
        anomalias[anomalias["anomalia"]]
        .sort_values("score_ml", ascending=False)
        [["semana", "produto", "escopo", "preco", "variacao_semanal", "tipo", "abrangencia"]]
        .reset_index(drop=True)
    )

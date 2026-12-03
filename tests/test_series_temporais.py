"""Testes das séries semanais, da detecção de anomalias, da previsão e da aba do dashboard.

Usam uma base sintética pequena (preços que seguem um passeio aleatório suave),
na qual dá para injetar choques conhecidos e conferir se são encontrados.
"""
import numpy as np
import pandas as pd
import pytest

from dashboard import logica
from src import previsao
from src.anomalias import detectar_anomalias, resumo_anomalias, z_robusto
from src.series_temporais import BRASIL, MIN_SEMANAS, montar_series_semanais

SEMANAS = MIN_SEMANAS + 20
INICIO = pd.Timestamp("2021-01-04")  # uma segunda-feira
ESTADOS = {"SP": "SE", "RJ": "SE", "PR": "S", "BA": "NE"}
PRODUTOS = {"GASOLINA": 6.0, "ETANOL": 4.0}
COLETAS = 12


def base_sintetica(choques: dict | None = None, semente: int = 0) -> pd.DataFrame:
    """Base no formato tratado. ``choques``: {(estado ou "todos", semana): fator}."""
    rng = np.random.default_rng(semente)
    choques = choques or {}
    linhas = []
    for produto, preco_inicial in PRODUTOS.items():
        tendencia = preco_inicial * np.exp(np.cumsum(rng.normal(0, 0.003, SEMANAS)))
        for i, (estado, regiao) in enumerate(ESTADOS.items()):
            nivel = tendencia * (1 + 0.03 * i)
            for (alvo, semana), fator in choques.items():
                if alvo in (estado, "todos"):
                    nivel = nivel.copy()
                    nivel[semana:] *= fator
            for semana in range(SEMANAS):
                data = INICIO + pd.Timedelta(weeks=semana)
                precos = nivel[semana] * (1 + rng.normal(0, 0.002, COLETAS))
                for preco in precos:
                    linhas.append((data, regiao, estado, produto, preco))
    df = pd.DataFrame(linhas, columns=["data_coleta", "regiao", "estado", "produto", "valor_venda"])
    for coluna in ["regiao", "estado", "produto"]:
        df[coluna] = df[coluna].astype("category")
    return df


@pytest.fixture(scope="module")
def series():
    return montar_series_semanais(base_sintetica())


# --------------------------------------------------------------------------- séries
def test_series_brasil_e_estados(series):
    assert set(series["escopo"]) == {BRASIL, *ESTADOS}
    por_serie = series.groupby(["produto", "escopo"]).size()
    assert len(por_serie) == len(PRODUTOS) * (len(ESTADOS) + 1)
    assert (por_serie == SEMANAS).all()  # todas as semanas do período, sem buracos
    assert series.loc[series["escopo"] == "SP", "regiao"].unique().tolist() == ["SE"]


def test_semana_com_poucas_coletas_vira_lacuna_interpolada():
    df = base_sintetica()
    semana = INICIO + pd.Timedelta(weeks=100)
    ficam = df[(df["data_coleta"] != semana) | (df["estado"] == "SP")]
    # na semana 100 só SP tem coletas (12 de 48): 25% da mediana, acima do limite de 20%
    ficam = ficam[~((ficam["data_coleta"] == semana) & (ficam.groupby(
        ["data_coleta", "produto"], observed=True).cumcount() >= 3))]
    resultado = montar_series_semanais(ficam)
    linha = resultado[
        (resultado["escopo"] == BRASIL) & (resultado["produto"] == "GASOLINA")
        & (resultado["semana"] == semana)
    ].iloc[0]
    assert linha["imputado"] and linha["coletas"] == 3
    assert linha["preco"] == pytest.approx(
        resultado[(resultado["escopo"] == BRASIL) & (resultado["produto"] == "GASOLINA")]
        .set_index("semana")["preco"].loc[[semana - pd.Timedelta(weeks=1),
                                           semana + pd.Timedelta(weeks=1)]].mean()
    )


def test_estado_com_pouco_historico_fica_de_fora():
    df = base_sintetica()
    df = df[~((df["estado"] == "BA") & (df["data_coleta"] > INICIO + pd.Timedelta(weeks=100)))]
    resultado = montar_series_semanais(df)
    assert "BA" not in set(resultado["escopo"])


# --------------------------------------------------------------------------- anomalias
def test_z_robusto_so_usa_o_passado():
    serie = pd.Series(np.random.default_rng(1).normal(0, 0.01, 60))
    alterada = serie.copy()
    alterada.iloc[40:] = 5.0  # muda o futuro
    assert z_robusto(serie, 0.004)[:40].equals(z_robusto(alterada, 0.004)[:40])


def test_detecta_choque_local():
    semana = 150
    df = base_sintetica({("RJ", semana): 1.12})
    anomalias = detectar_anomalias(montar_series_semanais(df))
    linha = anomalias[
        (anomalias["escopo"] == "RJ") & (anomalias["produto"] == "GASOLINA")
        & (anomalias["semana"] == INICIO + pd.Timedelta(weeks=semana))
    ].iloc[0]
    assert linha["anomalia"]
    assert linha["tipo"] == "alta brusca"
    assert linha["abrangencia"] == "local"
    assert linha["variacao_semanal"] == pytest.approx(12, abs=1.5)


def test_choque_nacional():
    semana = 150
    df = base_sintetica({("todos", semana): 0.88})
    anomalias = detectar_anomalias(montar_series_semanais(df))
    na_semana = anomalias[
        (anomalias["semana"] == INICIO + pd.Timedelta(weeks=semana)) & anomalias["anomalia"]
    ]
    assert len(na_semana) >= len(ESTADOS)
    assert set(na_semana["abrangencia"]) == {"nacional"}
    assert set(na_semana["tipo"]) == {"queda brusca"}


def test_poucas_anomalias_em_serie_tranquila(series):
    anomalias = detectar_anomalias(series)
    assert anomalias["anomalia"].mean() < 0.02
    assert not anomalias.loc[anomalias["imputado"], "anomalia"].any()
    lista = resumo_anomalias(anomalias)
    assert len(lista) == anomalias["anomalia"].sum()


# --------------------------------------------------------------------------- previsão
@pytest.fixture(scope="module")
def backtest_rapido(series):
    original = previsao.SEMANAS_BACKTEST
    previsao.SEMANAS_BACKTEST = 24  # poucas origens: deixa o teste rápido
    try:
        yield previsao.backtest(series)
    finally:
        previsao.SEMANAS_BACKTEST = original


def test_exemplos_de_treino_nao_olham_o_futuro(series):
    log_precos = previsao._log_precos(series)
    painel = previsao._painel(log_precos)
    origem = log_precos.index[150]
    treino = previsao._exemplos_treino(painel, origem)
    semana_alvo = treino["semana"] + pd.to_timedelta(treino["h"] * 7, unit="D")
    assert (semana_alvo <= origem).all()
    assert set(treino["h"]) == set(range(1, previsao.HORIZONTE + 1))


def test_origens_do_backtest(series):
    semanas = previsao._log_precos(series).index
    origens = previsao.origens_backtest(semanas)
    assert origens == sorted(origens)
    assert origens[-1] + pd.Timedelta(weeks=previsao.HORIZONTE) == semanas[-1]


def test_backtest(backtest_rapido):
    assert set(backtest_rapido["modelo"]) == set(previsao.MODELOS)
    ingenuo = backtest_rapido[backtest_rapido["modelo"] == "ingenuo"]
    # o ingênuo repete o mesmo preço em todos os horizontes de uma origem
    assert ingenuo.groupby(["produto", "escopo", "origem"])["previsto"].nunique().eq(1).all()
    assert backtest_rapido["erro_pct"].abs().mean() < 5


def test_metricas(backtest_rapido):
    tabela = previsao.metricas(backtest_rapido, ["produto"])
    assert tabela.loc[tabela["modelo"] == "ingenuo", "ganho_vs_ingenuo"].eq(0).all()
    melhores = previsao.melhor_modelo(backtest_rapido)
    assert set(melhores.index) == set(PRODUTOS)


def test_previsao_futura(series, backtest_rapido):
    futuro = previsao.prever_futuro(series, backtest_rapido)
    assert futuro["origem"].nunique() == 1
    assert futuro["semana"].min() == series["semana"].max() + pd.Timedelta(weeks=1)
    assert (futuro["limite_inferior"] <= futuro["limite_superior"]).all()
    melhores = futuro[futuro["melhor_modelo"]]
    assert melhores.groupby("produto")["modelo"].nunique().eq(1).all()
    assert len(melhores) == len(PRODUTOS) * (len(ESTADOS) + 1) * previsao.HORIZONTE


# --------------------------------------------------------------------------- dashboard
@pytest.fixture(scope="module")
def modelagem(tmp_path_factory, series, backtest_rapido):
    from src.modelagem import _compactar

    pasta = tmp_path_factory.mktemp("dados")
    _compactar(detectar_anomalias(series)).to_parquet(pasta / "series_semanais.parquet")
    _compactar(previsao.prever_futuro(series, backtest_rapido)).to_parquet(
        pasta / "previsoes_semanais.parquet"
    )
    _compactar(previsao.metricas(backtest_rapido, ["produto", "escopo", "h"])).to_parquet(
        pasta / "metricas_backtest.parquet"
    )
    return pasta


def test_dashboard_carrega_modelagem(modelagem, tmp_path):
    assert logica.tem_modelagem(modelagem)
    assert not logica.tem_modelagem(tmp_path)
    dados = logica.carregar_modelagem(modelagem)
    escopos = logica.escopos_disponiveis(dados["series"], "GASOLINA")
    assert escopos == [BRASIL, "BA", "PR", "RJ", "SP"]
    modelo = logica.melhor_modelo(dados["previsoes"], "GASOLINA")
    historico, prev = logica.serie_e_previsao(dados, "GASOLINA", "SP", modelo)
    assert len(historico) == SEMANAS and len(prev) == previsao.HORIZONTE


def test_comparacao_modelos_igual_ao_backtest(modelagem, backtest_rapido):
    dados = logica.carregar_modelagem(modelagem)
    tabela = logica.comparacao_modelos(dados["metricas"], "ETANOL").set_index("modelo")
    esperado = previsao.metricas(backtest_rapido, ["produto"])
    esperado = esperado[esperado["produto"] == "ETANOL"].set_index("modelo")
    for modelo in previsao.MODELOS:
        assert tabela.loc[modelo, "mape"] == pytest.approx(esperado.loc[modelo, "mape"], rel=1e-3)


def test_lista_anomalias_filtra():
    series = pd.DataFrame({
        "produto": ["GASOLINA"] * 3 + ["ETANOL"],
        "escopo": ["SP", "RJ", "SP", "SP"],
        "semana": pd.to_datetime(["2024-01-01", "2024-02-05", "2024-03-04", "2024-01-01"]),
        "preco": [6.0, 6.1, 6.2, 4.0],
        "variacao_semanal": [5.0, -6.0, 0.1, 7.0],
        "anomalia": [True, True, False, True],
        "tipo": ["alta brusca", "queda brusca", None, "alta brusca"],
        "abrangencia": ["local", "nacional", None, "local"],
    })
    lista = logica.lista_anomalias(series, "GASOLINA", ["SP", "RJ"])
    assert lista["semana"].tolist() == list(pd.to_datetime(["2024-02-05", "2024-01-01"]))
    assert logica.lista_anomalias(series, "GASOLINA", ["SP"])["escopo"].tolist() == ["SP"]
    assert logica.lista_anomalias(
        series, "GASOLINA", inicio=pd.Timestamp("2024-02-01")
    )["escopo"].tolist() == ["RJ"]

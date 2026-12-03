"""Séries temporais com machine learning: detecção de anomalias e previsão de preços.

Usa a base tratada (``data/processed/dados_anp_tratados.parquet``, gerada por
``python src/main.py``) e grava:

- ``dashboard/dados/series_semanais.parquet``: preço semanal (Brasil e estados)
  com as medidas de anomalia de cada semana;
- ``dashboard/dados/previsoes_semanais.parquet``: previsões das próximas
  semanas de todos os modelos, com intervalo de 80%;
- ``dashboard/dados/metricas_backtest.parquet``: erro de cada modelo no
  backtest, por produto, série e horizonte;
- ``data/processed/backtest.parquet``: todas as previsões do backtest (não
  versionado; usado no notebook ``Series_temporais_ML.ipynb``);
- com ``--graficos``, três gráficos em ``outputs/``.

Uso, a partir da raiz do projeto (leva cerca de 2 minutos):
    python src/modelagem.py
    python src/modelagem.py --graficos
    python src/main.py --ml            # roda o pipeline completo e depois esta etapa
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # permite rodar `python src/modelagem.py`
    sys.path.insert(0, str(ROOT))

from src.anomalias import detectar_anomalias, resumo_anomalias  # noqa: E402
from src.previsao import (  # noqa: E402
    NOMES_MODELOS,
    backtest,
    melhor_modelo,
    metricas,
    prever_futuro,
)
from src.series_temporais import BRASIL, montar_series_semanais, resumo_cobertura  # noqa: E402

PROCESSED = ROOT / "data" / "processed" / "dados_anp_tratados.parquet"
ARQUIVO_BACKTEST = ROOT / "data" / "processed" / "backtest.parquet"
PASTA_DASHBOARD = ROOT / "dashboard" / "dados"
ARQUIVO_SERIES = PASTA_DASHBOARD / "series_semanais.parquet"
ARQUIVO_PREVISOES = PASTA_DASHBOARD / "previsoes_semanais.parquet"
ARQUIVO_METRICAS = PASTA_DASHBOARD / "metricas_backtest.parquet"
OUTPUTS = ROOT / "outputs"


def _compactar(tabela: pd.DataFrame) -> pd.DataFrame:
    """Reduz o tamanho dos arquivos do dashboard (versionados): float32 e texto como categoria."""
    tabela = tabela.copy()
    for coluna in tabela.columns:
        if tabela[coluna].dtype == "float64":
            tabela[coluna] = tabela[coluna].astype("float32")
        elif tabela[coluna].dtype == "object" or str(tabela[coluna].dtype) == "str":
            tabela[coluna] = tabela[coluna].astype("category")
    return tabela


def executar(
    df: pd.DataFrame,
    pasta_dashboard: str | Path = PASTA_DASHBOARD,
    arquivo_backtest: str | Path | None = ARQUIVO_BACKTEST,
    output_dir: str | Path | None = None,
    verbose: bool = True,
) -> dict[str, pd.DataFrame]:
    """Roda toda a etapa de séries temporais e grava os resultados."""
    log = print if verbose else (lambda *_: None)
    pasta = Path(pasta_dashboard)
    pasta.mkdir(parents=True, exist_ok=True)

    log("Montando as séries semanais...")
    series = montar_series_semanais(df)
    cobertura = resumo_cobertura(series)
    log(f"  {series.groupby(['produto', 'escopo']).ngroups} séries "
        f"(Brasil + estados com dados suficientes):")
    log("  " + cobertura.to_string(index=False).replace("\n", "\n  "))

    log("Detectando anomalias...")
    anomalias = detectar_anomalias(series)
    para_dashboard = anomalias.drop(
        columns=["score_ml", "anomalia_estatistica", "anomalia_ml"]
    ).round({"preco": 3, "variacao_semanal": 2, "z_variacao": 1, "z_descolamento": 1})
    _compactar(para_dashboard).to_parquet(pasta / ARQUIVO_SERIES.name, index=False)

    log("Backtest dos modelos de previsão (validação no passado)...")
    resultado = backtest(series, verbose=verbose)
    if arquivo_backtest:
        Path(arquivo_backtest).parent.mkdir(parents=True, exist_ok=True)
        resultado.to_parquet(arquivo_backtest, index=False)
    metricas_series = metricas(resultado, ["produto", "escopo", "h"])
    _compactar(metricas_series.round(3)).to_parquet(pasta / ARQUIVO_METRICAS.name, index=False)

    log("Previsão das próximas semanas...")
    previsoes = prever_futuro(series, resultado)
    _compactar(previsoes.round(3)).to_parquet(pasta / ARQUIVO_PREVISOES.name, index=False)

    if output_dir:
        import matplotlib

        matplotlib.use("Agg")
        from src.visualization import (
            grafico_anomalias_brasil,
            grafico_erro_por_horizonte,
            grafico_previsao_brasil,
        )

        log(f"Gerando gráficos em {output_dir} ...")
        grafico_anomalias_brasil(anomalias, output_dir)
        grafico_previsao_brasil(series, previsoes, output_dir=output_dir)
        grafico_erro_por_horizonte(metricas(resultado, ["h"]), output_dir)

    return {
        "series": anomalias,
        "backtest": resultado,
        "metricas": metricas(resultado, ["produto"]),
        "previsoes": previsoes,
    }


def imprimir_resumo(resultados: dict[str, pd.DataFrame]) -> None:
    anomalias = resultados["series"]
    lista = resumo_anomalias(anomalias)
    print(f"\nAnomalias: {len(lista)} semanas "
          f"({(lista['abrangencia'] == 'nacional').sum()} em choques nacionais, "
          f"{(lista['abrangencia'] == 'local').sum()} locais). As 10 mais extremas:")
    print(lista.head(10).round({'preco': 2, 'variacao_semanal': 1}).to_string(index=False))

    tabela = resultados["metricas"].copy()
    tabela["modelo"] = tabela["modelo"].map(NOMES_MODELOS)
    print("\nErro no backtest (MAPE, %) e ganho em relação ao modelo ingênuo (%):")
    print(
        tabela.pivot(index="produto", columns="modelo", values="mape").round(2).to_string()
    )
    print("\nMelhor modelo por produto:")
    print(melhor_modelo(resultados["backtest"]).map(NOMES_MODELOS).to_string())

    prev = resultados["previsoes"]
    prev = prev[(prev["escopo"] == BRASIL) & prev["melhor_modelo"]]
    ultima = prev["h"].max()
    final = prev[prev["h"] == ultima][
        ["produto", "semana", "previsto", "limite_inferior", "limite_superior"]
    ]
    print(f"\nPrevisão para o Brasil daqui a {ultima} semanas (melhor modelo, intervalo de 80%):")
    print(final.assign(
        semana=final['semana'].dt.strftime('%d/%m/%Y')).round(2).to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Anomalias e previsões (séries temporais)")
    parser.add_argument("--graficos", action="store_true", help="gera os gráficos em outputs/")
    args = parser.parse_args()
    if not PROCESSED.exists():
        raise SystemExit(f"Base tratada não encontrada em {PROCESSED}. Rode `python src/main.py`.")
    print(f"Lendo {PROCESSED} ...")
    df = pd.read_parquet(PROCESSED)
    resultados = executar(df, output_dir=OUTPUTS if args.graficos else None)
    imprimir_resumo(resultados)


if __name__ == "__main__":
    main()

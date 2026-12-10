"""
Módulo responsável pelo processamento dos dados e aplicação da análise de sentimento
usando a biblioteca VaderSentiment, seguido da consolidação dos resultados processados.
"""
import multiprocessing
import re
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from .paths import PROCESSED, STAGING

# Limiares recomendados pelos autores do VADER para o escore 'compound'
POSITIVE_THRESHOLD = 0.05
NEGATIVE_THRESHOLD = -0.05

OUTPUT_COLUMNS = ["business_id", "name", "city", "state", "avg_stars", "review_count",
                  "review_id", "user_id", "user_stars", "date", "useful", "funny", "cool",
                  "text", "compound", "sentimento"]

_analyzer = None


def _get_analyzer() -> SentimentIntensityAnalyzer:
    """Cria o analisador uma vez por processo (antes era recriado a cada avaliação)."""
    global _analyzer
    if _analyzer is None:
        _analyzer = SentimentIntensityAnalyzer()
    return _analyzer


def classify_compound(compound: float) -> str:
    """Converte o escore 'compound' do VADER em positivo, negativo ou neutro."""
    if compound >= POSITIVE_THRESHOLD:
        return "positive"
    if compound <= NEGATIVE_THRESHOLD:
        return "negative"
    return "neutral"


def get_sentiment(text: str) -> str:
    """Classifica o sentimento de um texto."""
    return classify_compound(_get_analyzer().polarity_scores(text)["compound"])


def process_chunk(chunk: pd.DataFrame) -> pd.DataFrame:
    """Adiciona as colunas 'compound' e 'sentimento' a um bloco de avaliações."""
    analyzer = _get_analyzer()
    chunk = chunk.copy()
    chunk["compound"] = chunk["text"].map(lambda t: analyzer.polarity_scores(t)["compound"])
    chunk["sentimento"] = chunk["compound"].map(classify_compound)
    return chunk


def _part_number(path: Path) -> int:
    return int(re.search(r"_(\d+)\.parquet$", path.name).group(1))


def process_data_in_chunks(staging_dir: Path = STAGING, processed_dir: Path = PROCESSED,
                           num_workers: int | None = None) -> dict:
    """
    Processa os blocos de avaliações, aplica a análise de sentimento em paralelo e
    salva cada bloco processado na camada processed.

    Retorna contagens e tempo de execução, para registrar o volume processado.
    """
    staging_dir, processed_dir = Path(staging_dir), Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)
    for old in processed_dir.glob("review_sentiment_part_*.parquet"):
        old.unlink()

    parts = sorted(staging_dir.glob("review_part_*.parquet"), key=_part_number)
    if not parts:
        raise FileNotFoundError(f"Nenhum bloco review_part_*.parquet em {staging_dir}")

    business_df = pd.read_parquet(staging_dir / "business.parquet")
    num_workers = num_workers or multiprocessing.cpu_count()

    start, n_reviews = time.perf_counter(), 0
    # 'spawn' evita fork de um processo com threads (o Prefect roda tarefas em threads)
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=num_workers, mp_context=ctx) as executor:
        for part in parts:
            i = _part_number(part)
            reviews = pd.read_parquet(part)
            dados = pd.merge(reviews, business_df, on="business_id", how="inner")

            # divisão por posições: nunca gera passo zero, mesmo com menos linhas que workers
            bounds = np.linspace(0, len(dados), num_workers + 1).astype(int)
            pieces = [dados.iloc[a:b] for a, b in zip(bounds[:-1], bounds[1:]) if b > a]
            dados = pd.concat(list(executor.map(process_chunk, pieces))) if pieces else dados.assign(
                compound=pd.Series(dtype=float), sentimento=pd.Series(dtype=str))

            dados[[c for c in OUTPUT_COLUMNS if c in dados.columns]].to_parquet(
                processed_dir / f"review_sentiment_part_{i}.parquet", index=False, engine="pyarrow")
            n_reviews += len(dados)
            print(f"Bloco {i} processado: {len(dados)} avaliações.")

    elapsed = time.perf_counter() - start
    print(f"Sentimento calculado para {n_reviews} avaliações em {elapsed:.1f} s com {num_workers} processos.")
    return {"blocos": len(parts), "avaliacoes": n_reviews, "segundos": round(elapsed, 1),
            "processos": num_workers}


def consolidate_results(output_format: str = "parquet", processed_dir: Path = PROCESSED) -> Path:
    """
    Consolida os blocos processados em um único arquivo.

    Correção: antes 'processed_dir' era uma string e '.glob' falhava; o erro era
    engolido pelo except, e a consolidação nunca acontecia.
    """
    if output_format not in ("parquet", "csv"):
        raise ValueError("Formato de saída não suportado. Escolha 'parquet' ou 'csv'.")

    processed_dir = Path(processed_dir)
    files = sorted(processed_dir.glob("review_sentiment_part_*.parquet"), key=_part_number)
    if not files:
        raise FileNotFoundError(f"Nenhum arquivo processado em {processed_dir}")

    consolidated = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    out = processed_dir / f"review_sentiment_consolidated.{output_format}"
    if output_format == "parquet":
        consolidated.to_parquet(out, index=False, engine="pyarrow")
    else:
        consolidated.to_csv(out, index=False)
    print(f"Resultados consolidados ({len(consolidated)} avaliações) salvos em {out}")
    return out

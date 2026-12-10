"""
Módulo responsável pela conversão dos arquivos JSON brutos para Parquet e
aplicação de pré-processamento básico nos dados.

Os erros não são mais capturados e impressos: eles sobem para o fluxo Prefect,
que passa a marcar a tarefa como falha quando algo dá errado.
"""
from pathlib import Path

import pandas as pd

from .paths import RAW, STAGING


def convert_business_json_to_parquet(raw_dir: Path = RAW, staging_dir: Path = STAGING) -> Path:
    """
    Converte o arquivo business.json para Parquet, renomeando e removendo
    registros inválidos ou com dados faltantes.

    Retorna o caminho do arquivo Parquet gerado.
    """
    raw_dir, staging_dir = Path(raw_dir), Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    business_df = pd.read_json(raw_dir / "business.json", lines=True)

    # 'stars' do negócio é a média das avaliações; renomeado para não colidir com a nota do usuário
    business_df = business_df.rename(columns={"stars": "avg_stars"})
    business_df = business_df.dropna(subset=["business_id", "avg_stars"])

    out = staging_dir / "business.parquet"
    business_df.to_parquet(out, index=False, engine="pyarrow")
    print(f"business.json convertido para Parquet: {len(business_df)} negócios.")
    return out


def convert_review_json_to_parquet_in_chunks(chunksize: int = 100_000,
                                             raw_dir: Path = RAW,
                                             staging_dir: Path = STAGING) -> int:
    """
    Converte o arquivo review.json para Parquet em blocos, aplicando limpeza básica.

    O texto não é mais convertido para minúsculas: o VADER usa a caixa alta como
    intensificador de sentimento, e o lowercase apagava esse sinal.

    Retorna o número de avaliações gravadas.
    """
    raw_dir, staging_dir = Path(raw_dir), Path(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)
    for old in staging_dir.glob("review_part_*.parquet"):
        old.unlink()  # evita misturar blocos de uma execução anterior maior

    total = 0
    reader = pd.read_json(raw_dir / "review.json", lines=True, chunksize=chunksize)
    for i, chunk in enumerate(reader):
        # 'stars' da avaliação é a nota dada pelo usuário
        chunk = chunk.rename(columns={"stars": "user_stars"})
        chunk = chunk.dropna(subset=["business_id", "review_id", "text", "user_stars"])
        chunk["text"] = chunk["text"].str.strip()

        chunk.to_parquet(staging_dir / f"review_part_{i}.parquet", index=False, engine="pyarrow")
        total += len(chunk)
        print(f"Bloco {i} do review.json convertido para Parquet ({len(chunk)} avaliações).")
    return total

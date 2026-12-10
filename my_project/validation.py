"""
Validação do VADER contra a nota dada pelo próprio usuário (user_stars).

O VADER é um classificador por léxico, sem treino nos dados do Yelp. As estrelas
da avaliação servem como rótulo de referência aproximado:
1-2 estrelas = negativo, 3 = neutro, 4-5 = positivo.
"""
import json
from pathlib import Path

import pandas as pd

from .paths import PROCESSED

LABELS = ["negative", "neutral", "positive"]


def stars_to_label(stars: float) -> str:
    if stars <= 2:
        return "negative"
    if stars == 3:
        return "neutral"
    return "positive"


def agreement_report(df: pd.DataFrame) -> dict:
    """
    Compara 'sentimento' (VADER) com o rótulo derivado de 'user_stars'.

    Retorna acurácia, F1 por classe, F1 macro, matriz de confusão e a correlação
    de Spearman entre o escore 'compound' e as estrelas.
    """
    ref = df["user_stars"].map(stars_to_label)
    pred = df["sentimento"]
    confusion = pd.crosstab(ref, pred).reindex(index=LABELS, columns=LABELS, fill_value=0)

    f1 = {}
    for label in LABELS:
        tp = confusion.loc[label, label]
        precision = tp / confusion[label].sum() if confusion[label].sum() else 0.0
        recall = tp / confusion.loc[label].sum() if confusion.loc[label].sum() else 0.0
        f1[label] = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    report = {
        "n": int(len(df)),
        "acuracia": float((ref == pred).mean()),
        "f1_por_classe": {k: round(float(v), 4) for k, v in f1.items()},
        "f1_macro": round(float(sum(f1.values()) / len(f1)), 4),
        "spearman_compound_estrelas": round(float(df["compound"].corr(df["user_stars"], method="spearman")), 4),
        "distribuicao_vader": {k: int(v) for k, v in pred.value_counts().reindex(LABELS, fill_value=0).items()},
        "distribuicao_estrelas": {k: int(v) for k, v in ref.value_counts().reindex(LABELS, fill_value=0).items()},
        "matriz_confusao": {"linhas_referencia": LABELS, "colunas_vader": LABELS,
                            "valores": confusion.values.tolist()},
    }
    report["acuracia"] = round(report["acuracia"], 4)
    return report


def validate_against_stars(processed_dir: Path = PROCESSED) -> dict:
    """Lê o arquivo consolidado, calcula o relatório e o salva em JSON."""
    processed_dir = Path(processed_dir)
    df = pd.read_parquet(processed_dir / "review_sentiment_consolidated.parquet",
                         columns=["user_stars", "compound", "sentimento"])
    report = agreement_report(df)
    out = processed_dir / "validation_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Acurácia {report['acuracia']:.3f}, F1 macro {report['f1_macro']:.3f} "
          f"em {report['n']} avaliações. Relatório em {out}")
    return report

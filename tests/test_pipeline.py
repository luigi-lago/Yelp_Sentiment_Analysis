"""
Testes do pipeline com um conjunto sintético pequeno (não usa os dados do Yelp).

Execute com:  python -m pytest -q
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from my_project import (  # noqa: E402
    agreement_report,
    classify_compound,
    consolidate_results,
    convert_business_json_to_parquet,
    convert_review_json_to_parquet_in_chunks,
    get_sentiment,
    process_data_in_chunks,
    validate_against_stars,
)

BUSINESSES = [
    {"business_id": "b1", "name": "Cafe A", "city": "Tampa", "state": "FL", "stars": 4.5, "review_count": 10},
    {"business_id": "b2", "name": "Diner B", "city": "Reno", "state": "NV", "stars": 2.0, "review_count": 5},
    {"business_id": "b3", "name": "Sem nota", "city": "Reno", "state": "NV", "stars": None, "review_count": 1},
]
TEXTS = [
    ("Amazing food and wonderful staff, I loved it!", 5),
    ("Terrible service, cold food, never coming back.", 1),
    ("The restaurant is on Main Street.", 3),
    ("Great place, really good coffee.", 4),
    ("Awful. Rude waiter and dirty tables.", 2),
    ("It was okay, nothing special.", 3),
    ("Best burger I have ever had!", 5),
]


def _write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


@pytest.fixture
def dirs(tmp_path):
    raw, staging, processed = tmp_path / "raw", tmp_path / "staging", tmp_path / "processed"
    raw.mkdir()
    _write_jsonl(raw / "business.json", BUSINESSES)
    reviews = [{"review_id": f"r{i}", "user_id": f"u{i}", "business_id": "b1" if i % 2 else "b2",
                "stars": s, "date": "2020-01-01", "useful": 0, "funny": 0, "cool": 0, "text": t}
               for i, (t, s) in enumerate(TEXTS)]
    reviews.append({"review_id": "r_vazio", "user_id": "u", "business_id": "b1", "stars": 4,
                    "date": "2020-01-01", "useful": 0, "funny": 0, "cool": 0, "text": None})
    reviews.append({"review_id": "r_orfao", "user_id": "u", "business_id": "b_inexistente", "stars": 4,
                    "date": "2020-01-01", "useful": 0, "funny": 0, "cool": 0, "text": "Fine."})
    _write_jsonl(raw / "review.json", reviews)
    return raw, staging, processed


def test_classify_thresholds():
    assert classify_compound(0.05) == "positive"
    assert classify_compound(-0.05) == "negative"
    assert classify_compound(0.0) == "neutral"


def test_case_is_kept_for_vader():
    # o VADER intensifica palavras em caixa alta; o pipeline não pode mais fazer lowercase
    assert get_sentiment("This is GREAT") == "positive"
    from my_project.sentiment_analysis import _get_analyzer
    a = _get_analyzer()
    assert a.polarity_scores("This is GREAT")["compound"] > a.polarity_scores("this is great")["compound"]


def test_end_to_end(dirs):
    raw, staging, processed = dirs
    convert_business_json_to_parquet(raw, staging)
    n = convert_review_json_to_parquet_in_chunks(chunksize=3, raw_dir=raw, staging_dir=staging)
    assert n == len(TEXTS) + 1  # a avaliação sem texto sai; a órfã sai só no join
    assert len(list(staging.glob("review_part_*.parquet"))) == 3

    stage = pd.concat(pd.read_parquet(p) for p in staging.glob("review_part_*.parquet"))
    assert stage["text"].str.contains("Amazing").any()  # caixa preservada

    # 4 processos com blocos de até 3 linhas: o código antigo quebrava (passo zero no range)
    stats = process_data_in_chunks(staging, processed, num_workers=4)
    assert stats["avaliacoes"] == len(TEXTS)

    out = consolidate_results(processed_dir=processed)
    df = pd.read_parquet(out)
    assert len(df) == len(TEXTS)
    assert set(df["sentimento"]) <= {"positive", "negative", "neutral"}
    assert df.set_index("review_id").loc["r0", "sentimento"] == "positive"
    assert df.set_index("review_id").loc["r1", "sentimento"] == "negative"

    report = validate_against_stars(processed)
    assert report["n"] == len(TEXTS)
    assert (processed / "validation_report.json").exists()
    assert sum(sum(r) for r in report["matriz_confusao"]["valores"]) == len(TEXTS)


def test_consolidate_raises_without_files(tmp_path):
    with pytest.raises(FileNotFoundError):
        consolidate_results(processed_dir=tmp_path)


def test_consolidate_rejects_bad_format(tmp_path):
    with pytest.raises(ValueError):
        consolidate_results(output_format="xlsx", processed_dir=tmp_path)


def test_agreement_report_perfect():
    df = pd.DataFrame({"user_stars": [1, 3, 5], "compound": [-0.9, 0.0, 0.9],
                       "sentimento": ["negative", "neutral", "positive"]})
    r = agreement_report(df)
    assert r["acuracia"] == 1.0 and r["f1_macro"] == 1.0

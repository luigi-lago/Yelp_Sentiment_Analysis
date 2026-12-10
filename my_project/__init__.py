"""
Pacote my_project: conversão, análise de sentimento, consolidação e validação.
"""

from .data_processing import (
    convert_business_json_to_parquet,
    convert_review_json_to_parquet_in_chunks,
)
from .sentiment_analysis import (
    classify_compound,
    consolidate_results,
    get_sentiment,
    process_data_in_chunks,
)
from .validation import agreement_report, validate_against_stars

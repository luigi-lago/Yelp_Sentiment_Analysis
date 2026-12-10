"""
Flow Prefect para orquestrar o processamento de dados, análise de sentimento,
consolidação dos resultados e validação contra as estrelas.

As funções agora levantam exceções em caso de erro, então o Prefect marca a
tarefa como falha em vez de registrar sucesso.
"""

import os
import sys

# Adicionar o diretório raiz ao sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from prefect import flow, task
from my_project import consolidate_results, process_data_in_chunks, validate_against_stars


@task
def run_sentiment_analysis():
    """Processa os blocos e aplica a análise de sentimento; retorna volume e tempo."""
    return process_data_in_chunks()


@task
def run_consolidate_results():
    """Consolida os resultados processados em um único arquivo."""
    return consolidate_results()


@task
def run_validation():
    """Compara o VADER com as estrelas dadas pelos usuários."""
    return validate_against_stars()


@flow
def sentiment_analysis_flow():
    """Executa análise de sentimento, consolidação e validação, nessa ordem."""
    stats = run_sentiment_analysis()
    run_consolidate_results()
    report = run_validation()
    return {"processamento": stats, "validacao": report}


if __name__ == "__main__":
    sentiment_analysis_flow.with_options(name="Flow_Analise_Sentimento")()

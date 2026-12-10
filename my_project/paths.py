"""
Caminhos das camadas de dados, resolvidos a partir da raiz do projeto.

Assim os módulos funcionam de qualquer diretório de execução (antes, parte do
código usava 'data/...' e parte '../data/...').
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
STAGING = DATA / "staging"
PROCESSED = DATA / "processed"

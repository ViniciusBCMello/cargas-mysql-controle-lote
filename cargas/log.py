"""Log de execução: arquivo por dia + console, com marcadores fixos que a análise lê depois.

Marcadores: INICIO, RETENTATIVA, SUCESSO, DESCARTADO, FALHA.
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

FORMATO = "%(asctime)s [%(levelname)s] %(message)s"


def configurar(pasta: str | Path = "logs", nome: str = "cargas") -> logging.Logger:
    log = logging.getLogger("cargas")
    for antigo in list(log.handlers):  # reconfigurar troca a pasta (útil nos testes e em execuções seguidas)
        log.removeHandler(antigo)
        antigo.close()
    log.setLevel(logging.INFO)
    log.propagate = False
    Path(pasta).mkdir(parents=True, exist_ok=True)
    arquivo = logging.FileHandler(Path(pasta) / f"{nome}_{datetime.now():%Y%m%d}.log", encoding="utf-8")
    arquivo.setFormatter(logging.Formatter(FORMATO))
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter(FORMATO, "%H:%M:%S"))
    log.addHandler(arquivo)
    log.addHandler(console)
    return log


def silencioso() -> logging.Logger:
    """Logger para testes: não escreve em lugar nenhum."""
    log = logging.getLogger("cargas.teste")
    if not log.handlers:
        log.addHandler(logging.NullHandler())
        log.propagate = False
    return log

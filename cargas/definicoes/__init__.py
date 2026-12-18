"""Cargas disponíveis, na ordem em que o orquestrador roda.

A produção vem primeiro porque o absenteísmo usa a unidade de cada centro de custo que ela grava.
"""
from . import absenteismo, producao, turnover

ORDEM = [producao, turnover, absenteismo]
POR_NOME = {m.__name__.rsplit(".", 1)[-1]: m for m in ORDEM}
FONTES = [m.FONTE for m in ORDEM]

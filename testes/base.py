"""Ambiente de teste: dados fictícios numa pasta temporária e destino em SQLite.

O SQLite valida a lógica (transação, substituição, upsert, lote). Não valida o MySQL em si: para isso há
a demo com MySQL no Docker.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import create_engine, text

import gerar_dados
from cargas import esquema, lote
from cargas.definicoes import FONTES
from cargas.executor import Contexto
from cargas.log import silencioso

ANO, MESES = 2026, [10, 11, 12]


class BaseCarga(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cargas_"))
        self.entrada = self.tmp / "entrada"
        self.origem = self.tmp / "origem.db"
        self.gab = gerar_dados.gerar(self.entrada, self.origem, ANO, MESES)
        self.engine = create_engine(f"sqlite:///{(self.tmp / 'destino.db').as_posix()}")
        esquema.criar(self.engine)
        lote.registrar_fontes(self.engine, FONTES)
        self.ctx = Contexto(ano=ANO, meses=list(MESES), pasta=str(self.entrada),
                            origem_url=f"sqlite:///{self.origem.as_posix()}", log=silencioso())

    def tearDown(self):
        self.engine.dispose()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def contar(self, sql, **params):
        with self.engine.connect() as c:
            return c.execute(text(sql), params).scalar()

    def linhas(self, sql, **params):
        with self.engine.connect() as c:
            return c.execute(text(sql), params).all()

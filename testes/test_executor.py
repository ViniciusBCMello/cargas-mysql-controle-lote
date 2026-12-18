"""Retentativa, controle de lote e códigos de saída."""
import os
import unittest
from unittest import mock

import executar
from cargas.definicoes import producao
from cargas.executor import executar_carga
from cargas.lote import Resultado
from testes.base import BaseCarga


class CargaInstavel:
    """Falha nas primeiras `falhas` chamadas e depois funciona."""
    FONTE = producao.FONTE

    def __init__(self, falhas):
        self.falhas, self.chamadas = falhas, 0

    def executar(self, engine, id_lote, ctx):
        self.chamadas += 1
        if self.chamadas <= self.falhas:
            raise ConnectionError("origem indisponível")
        return producao.executar(engine, id_lote, ctx)


class TestRetentativa(BaseCarga):
    def test_recupera_na_segunda_tentativa(self):
        carga, espera = CargaInstavel(falhas=1), mock.Mock()
        self.assertEqual(executar_carga(carga, self.engine, self.ctx, 3, 5, dormir=espera), 0)
        espera.assert_called_once_with(5)
        lotes = self.linhas("SELECT tentativa, situacao FROM lote_carga ORDER BY id_lote")
        self.assertEqual([tuple(l) for l in lotes], [(1, "FALHA"), (2, "SUCESSO")])
        msg = self.contar("SELECT mensagem FROM lote_carga WHERE situacao='FALHA'")
        self.assertIn("origem indisponível", msg)

    def test_desiste_depois_das_tentativas(self):
        carga = CargaInstavel(falhas=99)
        self.assertEqual(executar_carga(carga, self.engine, self.ctx, 3, 0, dormir=mock.Mock()), 1)
        self.assertEqual(carga.chamadas, 3)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM lote_carga WHERE situacao='FALHA'"), 3)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM lote_carga WHERE situacao='EXECUTANDO'"), 0)

    def test_lote_fica_fechado_com_datas(self):
        executar_carga(producao, self.engine, self.ctx, 1, 0)
        ini, fim = self.linhas("SELECT iniciado_em, finalizado_em FROM lote_carga")[0]
        self.assertIsNotNone(fim)
        self.assertLessEqual(ini, fim)


class TestResultado(unittest.TestCase):
    def test_situacao(self):
        self.assertEqual(Resultado().situacao, "DESCARTADO")
        self.assertEqual(Resultado(competencias=["202610"]).situacao, "SUCESSO")


class TestOrquestrador(BaseCarga):
    def rodar(self, *args, **env):
        base = {"DESTINO_URL": str(self.engine.url), "ORIGEM_URL": self.ctx.origem_url, "ARQUIVOS_DIR": str(self.entrada)}
        base.update(env)
        with mock.patch.dict(os.environ, base, clear=False):
            return executar.main(["--logs", str(self.tmp / "logs"), "--ano", "2026", "--meses", "10-12",
                                  "--espera", "0", *args])

    def test_todas_as_cargas(self):
        self.assertEqual(self.rodar(), 0)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM lote_carga WHERE situacao='SUCESSO'"), 3)
        log = next((self.tmp / "logs").glob("*.log")).read_text(encoding="utf-8")
        for marcador in ("INICIO", "SUCESSO", "FIM"):
            self.assertIn(marcador, log)

    def test_sem_destino_sai_com_2(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(executar.main(["--logs", str(self.tmp / "logs")]), 2)

    def test_carga_desconhecida_sai_com_2(self):
        self.assertEqual(self.rodar("inexistente"), 2)

    def test_sem_origem_sai_com_2(self):
        os.environ.pop("ORIGEM_URL", None)
        with mock.patch.dict(os.environ, {"DESTINO_URL": str(self.engine.url)}):
            os.environ.pop("ORIGEM_URL", None)
            codigo = executar.main(["--logs", str(self.tmp / "logs"), "producao", "--meses", "10"])
        self.assertEqual(codigo, 2)

    def test_senha_nao_vai_para_o_log(self):
        from cargas.config import mascarar_url, url_destino
        with mock.patch.dict(os.environ, {"MYSQL_HOST": "db.invalid", "MYSQL_USER": "carga", "MYSQL_PASSWORD": "s3gr3d0!",
                                          "MYSQL_DB": "indicadores"}, clear=True):
            url = url_destino()
        self.assertIn("s3gr3d0", url.replace("%21", "!"))
        self.assertNotIn("s3gr3d0", mascarar_url(url))


if __name__ == "__main__":
    unittest.main()

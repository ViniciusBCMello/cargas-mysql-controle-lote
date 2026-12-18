import tempfile
import unittest
from datetime import date
from pathlib import Path

from cargas.competencia import competencia_de, faixa_do_mes, parse_meses
from cargas.leitura import (ErroDados, detectar_separador, escolher_encoding, limpar, nome_coluna, para_int,
                            para_segundos, reparar_acentos)


class TestConversoes(unittest.TestCase):
    def test_para_segundos(self):
        self.assertEqual(para_segundos("01:00:00"), 3600)
        self.assertEqual(para_segundos("26:30:00"), 26 * 3600 + 1800)   # acima de 24 h
        self.assertEqual(para_segundos("-00:30:00"), -1800)            # ajuste negativo
        self.assertEqual(para_segundos("00:00:01.6"), 2)
        self.assertEqual(para_segundos("90"), 90)
        self.assertEqual(para_segundos("1,5"), 2)
        self.assertIsNone(para_segundos(""))
        self.assertIsNone(para_segundos(None))
        self.assertIsNone(para_segundos(float("nan")))
        for ruim in ("xx:10", "1:2:3:4", "abc"):
            with self.assertRaises(ValueError):
                para_segundos(ruim)

    def test_para_int(self):
        self.assertEqual(para_int("123"), 123)
        self.assertEqual(para_int("123.0"), 123)
        self.assertEqual(para_int(" 7 "), 7)
        self.assertIsNone(para_int("ABC"))
        self.assertIsNone(para_int(""))
        self.assertIsNone(para_int("3000000000"))  # acima do limite de INT

    def test_limpar(self):
        self.assertIsNone(limpar("   "))
        self.assertIsNone(limpar(float("nan")))
        self.assertEqual(limpar(" abcdef ", 3), "abc")

    def test_reparar_acentos(self):
        self.assertEqual(reparar_acentos("ConceiÃ§Ã£o"), "Conceição")
        self.assertEqual(reparar_acentos("Conceição"), "Conceição")
        self.assertIsNone(reparar_acentos(None))

    def test_nome_coluna(self):
        self.assertEqual(nome_coluna("ponto[DATA]"), "DATA")
        self.assertEqual(nome_coluna("[Horas Perdidas]"), "Horas Perdidas")
        self.assertEqual(nome_coluna("MATRICULA"), "MATRICULA")


class TestArquivo(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def escrever(self, nome, conteudo, enc):
        caminho = self.pasta / nome
        caminho.write_bytes(conteudo.encode(enc))
        return caminho

    def test_encoding_e_separador(self):
        c = self.escrever("a.csv", "DATA;NOME\n2026-01-01;João\n", "latin-1")
        self.assertEqual(escolher_encoding(c), "latin-1")
        self.assertEqual(detectar_separador(c, "latin-1"), ";")
        c = self.escrever("b.csv", "\ufeffDATA\tNOME\n2026-01-01\tJoão\n", "utf-8")
        self.assertEqual(escolher_encoding(c), "utf-8-sig")
        self.assertEqual(detectar_separador(c, "utf-8-sig"), "\t")

    def test_sem_separador_e_erro_de_dados(self):
        c = self.escrever("c.csv", "SO_UMA_COLUNA\n1\n", "utf-8")
        with self.assertRaises(ErroDados):
            detectar_separador(c, "utf-8")


class TestCompetencia(unittest.TestCase):
    def test_parse_meses(self):
        self.assertEqual(parse_meses("1-3"), [1, 2, 3])
        self.assertEqual(parse_meses("3,1, 2"), [1, 2, 3])
        self.assertEqual(parse_meses("11"), [11])
        for ruim in ("0", "13", "1-13", ""):
            with self.assertRaises(ValueError):
                parse_meses(ruim)

    def test_faixa_vira_o_ano(self):
        self.assertEqual(faixa_do_mes("202612"), (date(2026, 12, 1), date(2027, 1, 1)))
        self.assertEqual(faixa_do_mes("202602"), (date(2026, 2, 1), date(2026, 3, 1)))

    def test_competencia_de(self):
        self.assertEqual(competencia_de("2026-01-20T00:00:00"), "202601")
        self.assertIsNone(competencia_de("20/01/2026"))
        self.assertIsNone(competencia_de(""))
        self.assertIsNone(competencia_de(None))


if __name__ == "__main__":
    unittest.main()

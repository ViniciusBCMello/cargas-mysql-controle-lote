"""Cargas contra o gabarito do gerador de dados, que é calculado de forma independente."""
import unittest
from unittest import mock

from cargas.definicoes import absenteismo, producao, turnover
from cargas.executor import executar_carga
from testes.base import BaseCarga


class TestTurnover(BaseCarga):
    def test_grava_o_esperado_por_mes(self):
        self.assertEqual(executar_carga(turnover, self.engine, self.ctx, 1, 0), 0)
        for comp, esperado in self.gab["turnover"].items():
            gravadas = self.contar("SELECT COUNT(*) FROM turnover WHERE strftime('%Y%m', data_demissao) = :c", c=comp)
            self.assertEqual(gravadas, esperado["gravadas"], comp)
        lote = self.linhas("SELECT situacao, total_recebido, total_aceito, total_rejeitado, total_duplicado FROM lote_carga")
        lidas = sum(g["lidas"] for g in self.gab["turnover"].values())
        aceitas = sum(g["gravadas"] for g in self.gab["turnover"].values())
        self.assertEqual(tuple(lote[0]), ("SUCESSO", lidas, aceitas, 6, 6))

    def test_acentos_reparados_e_nome_cortado(self):
        executar_carga(turnover, self.engine, self.ctx, 1, 0)
        nomes = [n for (n,) in self.linhas("SELECT nome FROM turnover")]
        self.assertTrue(any("Conceição" in n for n in nomes))
        self.assertFalse(any("Ã" in n for n in nomes))
        self.assertEqual(max(len(n) for n in nomes), 50)

    def test_reexecucao_nao_duplica(self):
        executar_carga(turnover, self.engine, self.ctx, 1, 0)
        antes = self.contar("SELECT COUNT(*) FROM turnover")
        executar_carga(turnover, self.engine, self.ctx, 1, 0)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM turnover"), antes)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM lote_carga WHERE situacao='SUCESSO'"), 2)

    def test_arquivo_sem_linha_valida_preserva_o_mes(self):
        executar_carga(turnover, self.engine, self.ctx, 1, 0)
        antes = self.contar("SELECT COUNT(*) FROM turnover WHERE strftime('%Y%m', data_demissao)='202611'")
        (self.entrada / "turnover_202611.csv").write_text("DATA;MAT;NOME;JC;CC\n", encoding="utf-8")
        self.ctx.meses = [11]
        self.assertEqual(executar_carga(turnover, self.engine, self.ctx, 1, 0), 0)
        depois = self.contar("SELECT COUNT(*) FROM turnover WHERE strftime('%Y%m', data_demissao)='202611'")
        self.assertEqual(depois, antes)
        self.assertEqual(self.contar("SELECT situacao FROM lote_carga ORDER BY id_lote DESC LIMIT 1"), "DESCARTADO")

    def test_falha_no_insert_desfaz_o_delete(self):
        executar_carga(turnover, self.engine, self.ctx, 1, 0)
        antes = self.contar("SELECT COUNT(*) FROM turnover")
        original = turnover.substituir

        def quebra(conn, tabela, filtro, registros):
            original(conn, tabela, filtro, registros[:3])   # apaga o mês e insere só 3 linhas...
            raise ConnectionError("conexão caiu no meio do insert")  # ...e cai antes do commit

        with mock.patch.object(turnover, "substituir", quebra):
            self.assertEqual(executar_carga(turnover, self.engine, self.ctx, 1, 0), 1)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM turnover"), antes)
        self.assertEqual(self.contar("SELECT situacao FROM lote_carga ORDER BY id_lote DESC LIMIT 1"), "FALHA")

    def test_coluna_faltando_e_erro_de_dados_sem_retentativa(self):
        (self.entrada / "turnover_202610.csv").write_text("A;B\n2026-10-01;1\n", encoding="utf-8")
        self.ctx.meses = [10]
        espera = mock.Mock()
        self.assertEqual(executar_carga(turnover, self.engine, self.ctx, 3, 0, dormir=espera), 1)
        espera.assert_not_called()
        self.assertEqual(self.contar("SELECT COUNT(*) FROM lote_carga"), 1)

    def test_mes_sem_arquivo_e_descartado_sem_erro(self):
        self.ctx.meses = [1]
        self.assertEqual(executar_carga(turnover, self.engine, self.ctx, 1, 0), 0)
        self.assertEqual(self.contar("SELECT situacao FROM lote_carga"), "DESCARTADO")


class TestAbsenteismo(BaseCarga):
    def test_consolidado_por_centro_de_custo(self):
        executar_carga(producao, self.engine, self.ctx, 1, 0)   # a unidade vem da produção
        self.assertEqual(executar_carga(absenteismo, self.engine, self.ctx, 1, 0), 0)
        for comp, esperado in self.gab["absenteismo"].items():
            gravado = {cc: (p, e, j, i, d, u) for cc, p, e, j, i, d, u in self.linhas(
                "SELECT centro_custo, horas_perdidas_seg, horas_escaladas_seg, horas_just_seg, horas_injust_seg, dias, "
                "id_unidade FROM absenteismo_mensal WHERE competencia = :c", c=comp)}
            self.assertEqual(set(gravado), set(esperado["centros"]), comp)
            for cc, v in esperado["centros"].items():
                self.assertEqual(gravado[cc], (v["perdidas"], v["escaladas"], v["just"], v["injust"], v["dias"],
                                               v["unidade"]), f"{comp} {cc}")

    def test_sem_producao_unidade_fica_nula(self):
        executar_carga(absenteismo, self.engine, self.ctx, 1, 0)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM absenteismo_mensal WHERE id_unidade IS NOT NULL"), 0)

    def test_rejeitadas_contadas(self):
        executar_carga(absenteismo, self.engine, self.ctx, 1, 0)
        rejeitadas = sum(g["rejeitadas"] for g in self.gab["absenteismo"].values())
        self.assertEqual(self.contar("SELECT total_rejeitado FROM lote_carga"), rejeitadas)


class TestProducao(BaseCarga):
    def test_grava_e_rejeita(self):
        self.assertEqual(executar_carga(producao, self.engine, self.ctx, 1, 0), 0)
        gravadas = sum(g["gravadas"] for g in self.gab["producao"].values())
        rejeitadas = sum(g["rejeitadas"] for g in self.gab["producao"].values())
        self.assertEqual(self.contar("SELECT COUNT(*) FROM producao_diaria"), gravadas)
        self.assertEqual(self.contar("SELECT total_rejeitado FROM lote_carga"), rejeitadas)

    def test_upsert_atualiza_sem_duplicar(self):
        executar_carga(producao, self.engine, self.ctx, 1, 0)
        total = self.contar("SELECT COUNT(*) FROM producao_diaria")
        import sqlite3
        con = sqlite3.connect(self.origem)
        con.execute("UPDATE base_producao SET chamadas = 7777 WHERE data = '2026-10-15' AND centro_custo = '10101'")
        con.commit()
        con.close()
        executar_carga(producao, self.engine, self.ctx, 1, 0)
        self.assertEqual(self.contar("SELECT COUNT(*) FROM producao_diaria"), total)
        self.assertEqual(self.contar(
            "SELECT chamadas FROM producao_diaria WHERE data='2026-10-15' AND centro_custo='10101'"), 7777)


if __name__ == "__main__":
    unittest.main()

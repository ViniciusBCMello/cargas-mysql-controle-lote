"""Demo ponta a ponta com dados fictícios. Cada cenário termina com verificações (assert).

    python demo_cargas.py            # destino em SQLite (não precisa de nada instalado)
    python demo_cargas.py --mysql    # sobe um MySQL 8.4 descartável no Docker e roda contra ele

No modo --mysql a senha do contêiner é gerada na hora e não é gravada em lugar nenhum; o contêiner é
removido no fim (use --manter para inspecionar depois).

Cenários:
 1. Esquema e catálogo de fontes criados pelo próprio orquestrador.
 2. Carga completa das três fontes: o que foi gravado bate com o gabarito do gerador.
 3. Reexecução: nada duplica; cada execução deixa o seu lote.
 4. Arquivo do mês sem nenhuma linha válida: lote DESCARTADO e o mês anterior preservado.
 5. Origem indisponível na primeira tentativa: lote FALHA, retentativa, lote SUCESSO.
 6. Arquivo com coluna faltando: FALHA sem retentativa, código de saída 1, dados anteriores intactos.
 7. Resumo da tabela de lote, a mesma consulta usada na análise de ganhos.
"""
import argparse
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from sqlalchemy import create_engine, text

import executar
import gerar_dados
from analise.relatorio_lotes import imprimir, resumo

ANO, MESES = 2026, [10, 11, 12]
CONTEINER = "cargas-demo-mysql"
PORTA = 3307


def titulo(t):
    print(f"\n== {t}")


def subir_mysql() -> str:
    senha = secrets.token_urlsafe(18)
    subprocess.run(["docker", "rm", "-f", CONTEINER], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", CONTEINER, "-e", f"MYSQL_ROOT_PASSWORD={senha}",
                    "-e", "MYSQL_DATABASE=indicadores", "-p", f"127.0.0.1:{PORTA}:3306", "mysql:8.4",
                    "--character-set-server=utf8mb4", "--collation-server=utf8mb4_0900_ai_ci"],
                   check=True, capture_output=True)
    url = f"mysql+pymysql://root:{senha}@127.0.0.1:{PORTA}/indicadores?charset=utf8mb4"
    eng = create_engine(url)
    print("   aguardando o MySQL aceitar conexões", end="", flush=True)
    for _ in range(90):
        try:
            with eng.connect() as c:
                c.execute(text("SELECT 1"))
            print(" pronto.")
            eng.dispose()
            return url
        except Exception:  # noqa: BLE001
            print(".", end="", flush=True)
            time.sleep(2)
    raise SystemExit("MySQL não subiu em 3 minutos.")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mysql", action="store_true", help="Rodar contra um MySQL 8.4 no Docker")
    p.add_argument("--manter", action="store_true", help="Não remover o contêiner nem a pasta temporária")
    a = p.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="demo_cargas_"))
    entrada, origem = tmp / "entrada", tmp / "origem.db"
    try:
        titulo("0. Dados fictícios")
        gab = gerar_dados.gerar(entrada, origem, ANO, MESES)
        print(f"   {len(list(entrada.glob('*.csv')))} arquivos e uma origem SQLite em {tmp}")

        url = subir_mysql() if a.mysql else f"sqlite:///{(tmp / 'destino.db').as_posix()}"
        motor = "MySQL 8.4 (Docker)" if a.mysql else "SQLite (use --mysql para o motor real)"
        print(f"   destino: {motor}")
        os.environ.update({"DESTINO_URL": url, "ORIGEM_URL": f"sqlite:///{origem.as_posix()}",
                           "ARQUIVOS_DIR": str(entrada)})
        logs = str(tmp / "logs")
        base = ["--logs", logs, "--ano", str(ANO), "--meses", "10-12", "--espera", "2"]
        eng = create_engine(url)
        q = lambda sql, **k: eng.connect().execute(text(sql), k).scalar()  # noqa: E731

        titulo("1. Esquema e fontes")
        assert executar.main(["--criar-esquema", "--logs", logs]) == 0
        assert q("SELECT COUNT(*) FROM fonte_carga") == 3
        print("   3 tabelas de dados, catálogo de fontes e tabela de lote criados.")

        titulo("2. Carga completa")
        assert executar.main(base) == 0
        esperado_turnover = sum(g["gravadas"] for g in gab["turnover"].values())
        esperado_producao = sum(g["gravadas"] for g in gab["producao"].values())
        esperado_abs = sum(len(g["centros"]) for g in gab["absenteismo"].values())
        assert q("SELECT COUNT(*) FROM turnover") == esperado_turnover
        assert q("SELECT COUNT(*) FROM producao_diaria") == esperado_producao
        assert q("SELECT COUNT(*) FROM absenteismo_mensal") == esperado_abs
        assert q("SELECT COUNT(*) FROM absenteismo_mensal WHERE id_unidade IS NULL") == 0
        cc, v = next(iter(gab["absenteismo"]["202611"]["centros"].items()))
        assert q("SELECT horas_perdidas_seg FROM absenteismo_mensal WHERE competencia='202611' AND centro_custo=:cc",
                 cc=cc) == v["perdidas"]
        # conferido em Python: a collation padrão do MySQL ignora acento, e LIKE '%Ã%' casaria com qualquer 'a'
        nomes = [n for (n,) in eng.connect().execute(text("SELECT nome FROM turnover"))]
        assert any("Conceição" in n for n in nomes) and not any("Ã" in n for n in nomes)
        print(f"   turnover {esperado_turnover}, produção {esperado_producao}, absenteísmo {esperado_abs} linhas: "
              "batem com o gabarito; acentos reparados.")

        titulo("3. Reexecução")
        assert executar.main(base) == 0
        assert q("SELECT COUNT(*) FROM turnover") == esperado_turnover
        assert q("SELECT COUNT(*) FROM producao_diaria") == esperado_producao
        assert q("SELECT COUNT(*) FROM absenteismo_mensal") == esperado_abs
        assert q("SELECT COUNT(*) FROM lote_carga WHERE situacao='SUCESSO'") == 6
        print("   Mesmas contagens; 6 lotes com SUCESSO (2 execuções x 3 cargas).")

        titulo("4. Arquivo sem linha válida")
        nov = "SELECT COUNT(*) FROM turnover WHERE data_demissao >= '2026-11-01' AND data_demissao < '2026-12-01'"
        antes = q(nov)
        arq = entrada / "turnover_202611.csv"
        guardado = arq.read_bytes()
        arq.write_text("DATA_DEMISSAO;MATRICULA;NOME;JUSTA_CAUSA;CENTRO_CUSTO\n", encoding="utf-8")
        assert executar.main(["turnover", "--logs", logs, "--ano", str(ANO), "--meses", "11"]) == 0
        assert q("SELECT situacao FROM lote_carga ORDER BY id_lote DESC LIMIT 1") == "DESCARTADO"
        assert q(nov) == antes
        arq.write_bytes(guardado)
        print(f"   Lote DESCARTADO; as {antes} linhas de novembro continuam lá.")

        titulo("5. Origem indisponível na primeira tentativa")
        escondido = tmp / "origem.fora"
        os.replace(origem, escondido)

        def voltar():
            time.sleep(1)
            os.replace(escondido, origem)
        threading.Thread(target=voltar).start()
        assert executar.main(["producao", *base]) == 0
        ultimos = eng.connect().execute(text(
            "SELECT tentativa, situacao FROM lote_carga ORDER BY id_lote DESC LIMIT 2")).all()[::-1]
        assert [tuple(r) for r in ultimos] == [(1, "FALHA"), (2, "SUCESSO")], ultimos
        assert q("SELECT COUNT(*) FROM producao_diaria") == esperado_producao
        print("   Tentativa 1: FALHA (origem fora). Tentativa 2: SUCESSO. Nada duplicado.")

        titulo("6. Arquivo com coluna faltando")
        antes_abs = q("SELECT SUM(horas_perdidas_seg) FROM absenteismo_mensal WHERE competencia='202610'")
        arq = entrada / "absenteismo_202610.csv"
        arq.write_text("ponto[DATA],ponto[CD_CENTRO_CUSTO]\n2026-10-01,10.101\n", encoding="utf-8")
        lotes_antes = q("SELECT COUNT(*) FROM lote_carga")
        assert executar.main(["absenteismo", "--logs", logs, "--ano", str(ANO), "--meses", "10", "--espera", "2"]) == 1
        assert q("SELECT COUNT(*) FROM lote_carga") == lotes_antes + 1          # sem retentativa
        assert q("SELECT situacao FROM lote_carga ORDER BY id_lote DESC LIMIT 1") == "FALHA"
        assert q("SELECT SUM(horas_perdidas_seg) FROM absenteismo_mensal WHERE competencia='202610'") == antes_abs
        print("   FALHA sem retentativa, código de saída 1; outubro intacto.")

        titulo("7. Resumo da tabela de lote")
        imprimir(resumo(eng))
        eng.dispose()

        print("\nOK: todos os cenários conferidos.")
        return 0
    finally:
        if a.mysql and not a.manter:
            subprocess.run(["docker", "rm", "-f", CONTEINER], capture_output=True)
        if not a.manter:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

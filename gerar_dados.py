"""Gera dados 100% fictícios para a demo e os testes, com os defeitos que os arquivos reais costumam ter.

Defeitos plantados de propósito:
- encodings diferentes por mês (UTF-8 com BOM e latin-1) e separadores diferentes (';', ',' e TAB);
- cabeçalho com acento corrompido e coluna vazia sobrando no fim;
- nomes com acento corrompido e nome maior que a coluna;
- linhas duplicadas, linhas de outro mês, matrícula inválida, centro de custo vazio, hora ilegível;
- horas acima de 24 h e ajustes negativos;
- na origem da produção: chamadas negativas e tempo ilegível.

Devolve (e grava em gabarito.json) o resultado esperado de cada carga, calculado aqui, de forma independente.

Uso: python gerar_dados.py --pasta entrada --origem origem_demo.db --ano 2026 --meses 10-12
"""
import argparse
import calendar
import csv
import json
import random
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

CENTROS = [f"{a}.{b:03d}" for a in (10, 20, 30) for b in (101, 202, 303)]  # 9 centros de custo
UNIDADES = {cc: (i % 3) + 1 for i, cc in enumerate(CENTROS)}             # unidade mais frequente de cada um
MOTIVOS = ["SEM JUSTA CAUSA", "PEDIDO DE DEMISSÃO", "TÉRMINO DE CONTRATO"]


def corromper(texto: str) -> str:
    """Simula UTF-8 lido como cp1252: 'Demissão' -> 'DemissÃ£o'."""
    return texto.encode("utf-8").decode("cp1252", errors="replace")


def hms(segundos: int) -> str:
    sinal = "-" if segundos < 0 else ""
    s = abs(segundos)
    return f"{sinal}{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def dias_do_mes(ano, mes):
    return [date(ano, mes, d) for d in range(1, calendar.monthrange(ano, mes)[1] + 1)]


def gerar_turnover(pasta: Path, ano: int, mes: int, rnd: random.Random, estilo: int) -> dict:
    comp = f"{ano}{mes:02d}"
    enc, sep = [("utf-8-sig", ";"), ("latin-1", ","), ("utf-8-sig", "\t")][estilo % 3]
    linhas, validas = [], []
    for i in range(1, 41 + mes):
        d = rnd.choice(dias_do_mes(ano, mes))
        nome = f"Colaborador {mes:02d}{i:02d} Conceição"
        if i == 3:
            nome = "Colaborador " + "Muito Comprido " * 5   # passa de 50 caracteres
        linha = [f"{d.isoformat()}T00:00:00", str(900000 + mes * 100 + i), nome,
                 rnd.choice(MOTIVOS), rnd.choice(CENTROS)]
        validas.append(linha)
        linhas.append(linha)
    linhas.append(list(linhas[0]))                                                    # duplicada
    linhas.append(list(linhas[1]))                                                    # duplicada
    outro = date(ano - 1, 12, 15) if mes == 1 else date(ano, mes - 1, 15)
    linhas.append([f"{outro.isoformat()}T00:00:00", "900999", "Colaborador Outro Mês", MOTIVOS[0], CENTROS[0]])
    linhas.append([f"{date(ano, mes, 2).isoformat()}T00:00:00", "ABC", "Colaborador Sem Matrícula", MOTIVOS[0], CENTROS[0]])
    rnd.shuffle(linhas)

    cabecalho = ["DATA_DEMISSÃO", "MATRICULA", "NOME", "JUSTA_CAUSA", "CENTRO_CUSTO", ""]
    caminho = pasta / f"turnover_{comp}.csv"
    with open(caminho, "w", encoding=enc, newline="") as f:
        w = csv.writer(f, delimiter=sep)
        # nos arquivos UTF-8 o cabeçalho chega corrompido; o latin-1 já é o defeito do outro mês
        w.writerow([corromper(c) for c in cabecalho] if enc == "utf-8-sig" else cabecalho)
        for linha in linhas:
            nome = corromper(linha[2]) if enc == "utf-8-sig" and "Conceição" in linha[2] else linha[2]
            w.writerow(linha[:2] + [nome] + linha[3:] + [""])
    return {"arquivo": caminho.name, "lidas": len(linhas), "gravadas": len(validas),
            "duplicadas": 2, "rejeitadas": 2, "nomes_cortados": 1}


def gerar_absenteismo(pasta: Path, ano: int, mes: int, rnd: random.Random) -> dict:
    comp = f"{ano}{mes:02d}"
    soma = defaultdict(lambda: [0, 0, 0, 0, set()])
    linhas, rejeitadas = [], 0
    for dia in dias_do_mes(ano, mes):
        if dia.weekday() == 6:
            continue
        for cc in CENTROS:
            for pessoa in range(3):
                esc = 6 * 3600 + 20 * 60
                perd = rnd.choice([0, 0, 0, 1800, 3600, esc])
                just = perd if perd == esc else 0
                injust = perd - just
                if pessoa == 2 and dia.day == 1:
                    perd, injust = -1800, -1800          # ajuste negativo lançado no ponto
                if pessoa == 0 and dia.day == 2:
                    esc = 26 * 3600                      # acúmulo acima de 24 h
                linhas.append([dia.isoformat(), cc, hms(perd), hms(esc), hms(just), hms(injust)])
                reg = soma[cc.replace(".", "")]
                for i, v in enumerate((perd, esc, just, injust)):
                    reg[i] += v
                reg[4].add(dia.isoformat())
    linhas.append([date(ano, mes, 5).isoformat(), "", "01:00:00", "06:20:00", "00:00:00", "01:00:00"])  # sem cc
    linhas.append([date(ano, mes, 6).isoformat(), CENTROS[0], "xx:10", "06:20:00", "00:00:00", "00:00:00"])  # hora ilegível
    outro = date(ano, mes, 1) - timedelta(days=1)
    linhas.append([outro.isoformat(), CENTROS[0], "01:00:00", "06:20:00", "00:00:00", "01:00:00"])  # outro mês
    rejeitadas = 3

    caminho = pasta / f"absenteismo_{comp}.csv"
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=",")
        w.writerow(["ponto[DATA]", "ponto[CD_CENTRO_CUSTO]", "[Horas Perdidas]", "[Horas Escaladas]",
                    "[Horas Perd. Justificada]", "[Horas Perd. Injustificada]"])
        w.writerows(linhas)
    return {"arquivo": caminho.name, "lidas": len(linhas), "rejeitadas": rejeitadas,
            "centros": {cc: {"perdidas": v[0], "escaladas": v[1], "just": v[2], "injust": v[3], "dias": len(v[4]),
                             "unidade": UNIDADES[next(c for c in CENTROS if c.replace(".", "") == cc)]}
                        for cc, v in soma.items()}}


def gerar_origem(caminho_db: Path, ano: int, meses: list, rnd: random.Random) -> dict:
    caminho_db.unlink(missing_ok=True)
    con = sqlite3.connect(caminho_db)
    con.execute("CREATE TABLE base_producao (data TEXT, centro_custo TEXT, unidade INTEGER, chamadas INTEGER, tempo_falado TEXT)")
    gabarito = {}
    for mes in meses:
        validas = rejeitadas = 0
        for dia in dias_do_mes(ano, mes):
            for cc in CENTROS:
                cc_sem_ponto = cc.replace(".", "")
                # a unidade "certa" aparece na maior parte dos dias; nos dias 1 e 2 vem outra
                unidade = UNIDADES[cc] if dia.day > 2 else (UNIDADES[cc] % 3) + 1
                chamadas = rnd.randint(50, 400)
                con.execute("INSERT INTO base_producao VALUES (?,?,?,?,?)",
                            (dia.isoformat(), cc_sem_ponto, unidade, chamadas, hms(chamadas * rnd.randint(150, 300))))
                validas += 1
        d = date(ano, mes, 10).isoformat()
        con.execute("INSERT INTO base_producao VALUES (?,?,?,?,?)", (d, "99999", 1, -5, "01:00:00"))   # negativa
        con.execute("INSERT INTO base_producao VALUES (?,?,?,?,?)", (d, "99998", 1, 10, "ab:cd"))      # tempo ruim
        rejeitadas += 2
        gabarito[f"{ano}{mes:02d}"] = {"lidas": validas + rejeitadas, "gravadas": validas, "rejeitadas": rejeitadas}
    con.commit()
    con.close()
    return gabarito


def gerar(pasta, origem, ano: int, meses: list, semente: int = 42) -> dict:
    pasta, origem = Path(pasta), Path(origem)
    pasta.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(semente)
    gab = {"ano": ano, "meses": meses, "turnover": {}, "absenteismo": {},
           "producao": gerar_origem(origem, ano, meses, rnd)}
    for i, mes in enumerate(meses):
        comp = f"{ano}{mes:02d}"
        gab["turnover"][comp] = gerar_turnover(pasta, ano, mes, rnd, i)
        gab["absenteismo"][comp] = gerar_absenteismo(pasta, ano, mes, rnd)
    (pasta / "gabarito.json").write_text(json.dumps(gab, ensure_ascii=False, indent=1), encoding="utf-8")
    return gab


if __name__ == "__main__":
    from cargas.competencia import parse_meses

    p = argparse.ArgumentParser()
    p.add_argument("--pasta", default="entrada")
    p.add_argument("--origem", default="origem_demo.db")
    p.add_argument("--ano", type=int, default=2026)
    p.add_argument("--meses", default="10-12")
    a = p.parse_args()
    g = gerar(a.pasta, a.origem, a.ano, parse_meses(a.meses))
    print(f"Dados gerados em {a.pasta} e {a.origem}: competências {', '.join(g['turnover'])}")

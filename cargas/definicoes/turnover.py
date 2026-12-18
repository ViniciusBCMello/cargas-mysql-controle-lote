"""Turnover: um arquivo por mês, uma linha por desligamento.

- A competência vem do nome do arquivo (`turnover_202611.csv`) e é conferida contra a data de cada linha.
- As colunas são lidas por posição: o cabeçalho costuma chegar com acento corrompido.
- O mês inteiro é substituído (DELETE + INSERT) numa transação. Mês sem nenhuma linha válida não é tocado.
"""
import glob
import os
from datetime import date

from sqlalchemy import and_

from ..competencia import competencia_de, competencias, faixa_do_mes
from ..destino import substituir
from ..esquema import turnover as tabela
from ..leitura import ErroDados, abrir_csv, hash_arquivo, limpar, para_int, reparar_acentos
from ..lote import Resultado

FONTE = {"id_fonte": 8, "codigo": "TURNOVER", "sistema": "ARQUIVO",
         "objeto_origem": "turnover_AAAAMM*.csv", "granularidade": "MENSAL"}

PADRAO = "turnover_{competencia}*.csv"
COLUNAS = ("data_demissao", "matricula", "nome", "justa_causa", "centro_custo")
TAMANHO_NOME = 50


def ler(caminho, competencia: str) -> tuple[list[dict], dict]:
    """Devolve (registros válidos sem duplicata, estatísticas)."""
    df, enc, sep = abrir_csv(caminho)
    # colunas vazias sobrando no fim da linha (separador a mais) são ignoradas
    if df.shape[1] > len(COLUNAS) and (df.iloc[:, len(COLUNAS):] == "").all().all():
        df = df.iloc[:, :len(COLUNAS)]
    if df.shape[1] != len(COLUNAS):
        raise ErroDados(f"{os.path.basename(caminho)}: esperava {len(COLUNAS)} colunas, veio {df.shape[1]}.")

    est = {"lidas": len(df), "rejeitadas": 0, "duplicadas": 0, "nomes_cortados": 0, "enc": enc, "sep": sep}
    registros, vistos = [], set()
    for data, mat, nome, jc, cc in df.itertuples(index=False, name=None):
        data = limpar(data)
        matricula = para_int(mat)
        if competencia_de(data) != competencia or matricula is None:
            est["rejeitadas"] += 1
            continue
        nome = reparar_acentos(limpar(nome))
        if nome and len(nome) > TAMANHO_NOME:
            est["nomes_cortados"] += 1
            nome = nome[:TAMANHO_NOME]
        linha = (date.fromisoformat(data[:10]), matricula, nome, limpar(jc, 50), limpar(cc, 50))
        if linha in vistos:
            est["duplicadas"] += 1
            continue
        vistos.add(linha)
        registros.append(dict(zip(COLUNAS, linha)))
    return registros, est


def executar(engine, id_lote: int, ctx) -> Resultado:
    res = Resultado()
    arquivos = []
    for comp in competencias(ctx.ano, ctx.meses):
        achados = sorted(glob.glob(os.path.join(ctx.pasta, PADRAO.format(competencia=comp))))
        if not achados:
            res.descartes.append(f"{comp}: arquivo não encontrado")
            continue
        arquivos.append((comp, achados[-1]))  # o mais recente pelo nome, se vier mais de um

    for comp, caminho in arquivos:
        nome_arq = os.path.basename(caminho)
        registros, est = ler(caminho, comp)
        res.somar(recebidas=est["lidas"], rejeitadas=est["rejeitadas"], duplicadas=est["duplicadas"])
        if not registros:
            res.descartes.append(f"{comp}: {nome_arq} sem linha válida; mês anterior preservado")
            continue
        for r in registros:
            r["id_lote"] = id_lote
        inicio, fim = faixa_do_mes(comp)
        with engine.begin() as conn:
            apagadas = substituir(conn, tabela,
                                  and_(tabela.c.data_demissao >= inicio, tabela.c.data_demissao < fim), registros)
        res.somar(aceitas=len(registros), substituidas=apagadas)
        res.competencias.append(comp)
        res.detalhes.append(
            f"{comp}: {est['lidas']} lidas, {len(registros)} gravadas, {est['rejeitadas']} rejeitadas, "
            f"{est['duplicadas']} duplicadas, {est['nomes_cortados']} nomes cortados "
            f"(substituiu {apagadas}; {est['enc']}, separador {est['sep']!r})")
        if len(arquivos) == 1:
            res.hash_arquivo = hash_arquivo(caminho)
    return res

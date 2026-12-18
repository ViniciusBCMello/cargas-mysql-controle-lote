"""Absenteísmo: um arquivo por mês, uma linha por colaborador por dia; grava o consolidado por centro de custo.

- O arquivo é lido em blocos (pode ter milhões de linhas) e somado por centro de custo, em segundos.
- As horas chegam como 'HH:MM:SS', podem passar de 24 h e ter sinal.
- A unidade de cada centro de custo vem da produção diária: a unidade mais frequente daquele centro.
- A competência inteira é substituída numa transação. Mês sem linha válida não é tocado.
"""
import glob
import os
from collections import Counter

from sqlalchemy import select

from ..competencia import competencias
from ..destino import substituir
from ..esquema import absenteismo_mensal as tabela
from ..esquema import producao_diaria
from ..leitura import ErroDados, abrir_csv, hash_arquivo, limpar, nome_coluna, para_segundos
from ..lote import Resultado

FONTE = {"id_fonte": 18, "codigo": "ABSENTEISMO", "sistema": "PLANILHA",
         "objeto_origem": "absenteismo_AAAAMM*.csv (exportação do ponto)", "granularidade": "DIARIA"}

PADRAO = "absenteismo_{competencia}*.csv"
BLOCO = 100_000
ORIGEM = {  # nome no arquivo (depois de tirar 'tabela[...]') -> campo
    "DATA": "data",
    "CD_CENTRO_CUSTO": "cc",
    "Horas Perdidas": "perdidas",
    "Horas Escaladas": "escaladas",
    "Horas Perd. Justificada": "just",
    "Horas Perd. Injustificada": "injust",
}


def mapa_unidades(conn) -> dict:
    """centro de custo -> unidade mais frequente na produção diária (empate: menor id)."""
    contagem = {}
    for cc, unidade in conn.execute(
        select(producao_diaria.c.centro_custo, producao_diaria.c.id_unidade)
        .where(producao_diaria.c.id_unidade.is_not(None))
    ):
        contagem.setdefault(cc, Counter())[unidade] += 1
    return {cc: sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for cc, c in contagem.items()}


def consolidar(caminho, competencia: str) -> tuple[dict, dict]:
    """Devolve (agregado por centro de custo, estatísticas). agregado[cc] = [perd, esc, just, injust, {datas}]."""
    blocos, enc, sep = abrir_csv(caminho, chunksize=BLOCO)
    agregado, est = {}, {"lidas": 0, "rejeitadas": 0, "enc": enc, "sep": sep}
    for bloco in blocos:
        bloco.columns = [nome_coluna(c) for c in bloco.columns]
        faltando = [c for c in ORIGEM if c not in bloco.columns]
        if faltando:
            raise ErroDados(f"{os.path.basename(caminho)}: colunas não encontradas: {faltando}")
        for data, cc, perd, esc, just, injust in bloco[list(ORIGEM)].itertuples(index=False, name=None):
            est["lidas"] += 1
            data = (data or "").strip()[:10]
            cc = limpar(cc)
            if data[:4] + data[5:7] != competencia or not cc:
                est["rejeitadas"] += 1
                continue
            try:
                horas = [para_segundos(v) or 0 for v in (perd, esc, just, injust)]
            except ValueError:
                est["rejeitadas"] += 1
                continue
            reg = agregado.setdefault(cc.replace(".", "")[:30], [0, 0, 0, 0, set()])
            for i, h in enumerate(horas):
                reg[i] += h
            reg[4].add(data)
    return agregado, est


def executar(engine, id_lote: int, ctx) -> Resultado:
    res = Resultado()
    with engine.connect() as conn:
        unidades = mapa_unidades(conn)

    arquivos = []
    for comp in competencias(ctx.ano, ctx.meses):
        achados = sorted(glob.glob(os.path.join(ctx.pasta, PADRAO.format(competencia=comp))))
        if achados:
            arquivos.append((comp, achados[-1]))
        else:
            res.descartes.append(f"{comp}: arquivo não encontrado")

    for comp, caminho in arquivos:
        nome_arq = os.path.basename(caminho)
        agregado, est = consolidar(caminho, comp)
        aceitas = est["lidas"] - est["rejeitadas"]
        res.somar(recebidas=est["lidas"], rejeitadas=est["rejeitadas"])
        if not agregado:
            res.descartes.append(f"{comp}: {nome_arq} sem linha válida; mês anterior preservado")
            continue
        registros = [{
            "competencia": comp, "centro_custo": cc,
            "horas_perdidas_seg": p, "horas_escaladas_seg": e, "horas_just_seg": j, "horas_injust_seg": i,
            "dias": len(datas), "arquivo_origem": nome_arq[:120], "id_unidade": unidades.get(cc), "id_lote": id_lote,
        } for cc, (p, e, j, i, datas) in sorted(agregado.items())]
        with engine.begin() as conn:
            apagadas = substituir(conn, tabela, tabela.c.competencia == comp, registros)
        sem_unidade = sum(r["id_unidade"] is None for r in registros)
        res.somar(aceitas=aceitas, substituidas=apagadas)
        res.competencias.append(comp)
        res.detalhes.append(
            f"{comp}: {est['lidas']} linhas lidas, {est['rejeitadas']} rejeitadas -> {len(registros)} centros de custo, "
            f"{sem_unidade} sem unidade (substituiu {apagadas})")
        if len(arquivos) == 1:
            res.hash_arquivo = hash_arquivo(caminho)
    return res

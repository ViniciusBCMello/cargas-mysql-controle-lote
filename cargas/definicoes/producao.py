"""Produção diária: lida do banco de origem (SQL Server em produção) e gravada no MySQL por upsert.

- Lê só a faixa dos meses pedidos, em blocos, sem trazer a tabela inteira para a memória.
- Upsert pela chave (data, centro de custo): linha corrigida na origem é atualizada, nunca duplicada.
- Linha com data fora da faixa, centro de custo vazio, chamadas negativas ou tempo ilegível é rejeitada.
"""
from datetime import date

from sqlalchemy import Date, bindparam, create_engine, text

from ..competencia import competencias, faixa_do_mes
from ..config import url_origem
from ..destino import upsert
from ..esquema import producao_diaria as tabela
from ..leitura import limpar, para_int, para_segundos
from ..lote import Resultado

FONTE = {"id_fonte": 5, "codigo": "PRODUCAO_DIARIA", "sistema": "SQL_SERVER",
         "objeto_origem": "dbo.base_producao", "granularidade": "DIARIA"}

BLOCO = 20_000
CONSULTA = text("""
    SELECT data, centro_custo, unidade, chamadas, tempo_falado
    FROM base_producao
    WHERE data >= :inicio AND data < :fim
    ORDER BY data, centro_custo
""").bindparams(bindparam("inicio", type_=Date), bindparam("fim", type_=Date))


def _data(valor):
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except (TypeError, ValueError):
        return None


def validar(linha, inicio: date, fim: date):
    """Linha da origem -> registro, ou None se for rejeitada."""
    data, cc, unidade, chamadas, tempo = linha
    data, cc, chamadas = _data(data), limpar(cc, 30), para_int(chamadas)
    if data is None or not (inicio <= data < fim) or not cc or chamadas is None or chamadas < 0:
        return None
    try:
        segundos = para_segundos(tempo)
    except ValueError:
        return None
    if segundos is None or segundos < 0:
        return None
    return {"data": data, "centro_custo": cc, "id_unidade": para_int(unidade),
            "chamadas": chamadas, "tempo_falado_seg": segundos}


def executar(engine, id_lote: int, ctx) -> Resultado:
    res = Resultado()
    origem = create_engine(ctx.origem_url or url_origem())
    try:
        for comp in competencias(ctx.ano, ctx.meses):
            inicio, fim = faixa_do_mes(comp)
            recebidas = rejeitadas = gravadas = 0
            with origem.connect() as src, engine.begin() as dst:
                cursor = src.execution_options(stream_results=True).execute(CONSULTA, {"inicio": inicio, "fim": fim})
                while lote_origem := cursor.fetchmany(BLOCO):
                    registros = []
                    for linha in lote_origem:
                        recebidas += 1
                        reg = validar(tuple(linha), inicio, fim)
                        if reg is None:
                            rejeitadas += 1
                            continue
                        reg["id_lote"] = id_lote
                        registros.append(reg)
                    upsert(dst, tabela, registros, chaves=["data", "centro_custo"])
                    gravadas += len(registros)
            res.somar(recebidas=recebidas, aceitas=gravadas, rejeitadas=rejeitadas)
            if gravadas:
                res.competencias.append(comp)
                res.detalhes.append(f"{comp}: {recebidas} lidas na origem, {gravadas} gravadas, {rejeitadas} rejeitadas")
            else:
                res.descartes.append(f"{comp}: nenhuma linha válida na origem")
    finally:
        origem.dispose()
    return res

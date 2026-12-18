"""Resumo da tabela de lote: execuções por mês e por fonte, como terminaram e quanto carregaram.

É a mesma consulta usada para levantar a evidência da versão em produção (ver ANALISE_GANHOS.md).

Uso: python -m analise.relatorio_lotes   (lê DESTINO_URL ou as variáveis MYSQL_*)
"""
from sqlalchemy import case, create_engine, func, select

from cargas.esquema import fonte_carga, lote_carga


def resumo(engine) -> list[dict]:
    mes = func.substr(func.cast(lote_carga.c.finalizado_em, fonte_carga.c.codigo.type), 1, 7)
    soma = lambda s: func.sum(case((lote_carga.c.situacao == s, 1), else_=0))  # noqa: E731
    consulta = (
        select(
            mes.label("mes"), fonte_carga.c.codigo.label("fonte"),
            func.count().label("execucoes"),
            soma("SUCESSO").label("sucesso"), soma("FALHA").label("falha"), soma("DESCARTADO").label("descartado"),
            func.coalesce(func.sum(lote_carga.c.total_recebido), 0).label("recebidas"),
            func.coalesce(func.sum(lote_carga.c.total_aceito), 0).label("aceitas"),
            func.coalesce(func.sum(lote_carga.c.total_rejeitado), 0).label("rejeitadas"),
        )
        .join(fonte_carga, fonte_carga.c.id_fonte == lote_carga.c.id_fonte)
        .where(lote_carga.c.finalizado_em.is_not(None))
        .group_by(mes, fonte_carga.c.codigo)
        .order_by(mes, fonte_carga.c.codigo)
    )
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(consulta)]


def imprimir(linhas: list[dict]) -> None:
    cab = ("mes", "fonte", "execucoes", "sucesso", "falha", "descartado", "recebidas", "aceitas", "rejeitadas")
    larg = {c: max(len(c), *(len(str(l[c])) for l in linhas)) if linhas else len(c) for c in cab}
    print("  ".join(c.ljust(larg[c]) for c in cab))
    for l in linhas:
        print("  ".join(str(l[c]).ljust(larg[c]) for c in cab))


if __name__ == "__main__":
    from cargas.config import url_destino

    eng = create_engine(url_destino())
    imprimir(resumo(eng))
    eng.dispose()

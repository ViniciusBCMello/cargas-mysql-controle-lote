"""Orquestrador: roda as cargas pedidas, em ordem, cada uma com controle de lote e retentativa.

Uso:
    python executar.py                          # todas, meses 1 a 12 do ano atual
    python executar.py turnover absenteismo --ano 2026 --meses 10-12
    python executar.py --criar-esquema          # cria as tabelas e registra as fontes, e sai

Variáveis de ambiente: veja .env.example. Código de saída: 0 ok, 1 alguma carga falhou, 2 configuração.
"""
import argparse
import sys
from datetime import date

from sqlalchemy import create_engine

from cargas import esquema, lote
from cargas.competencia import parse_meses
from cargas.config import ErroConfiguracao, mascarar_url, pasta_arquivos, url_destino
from cargas.definicoes import FONTES, ORDEM, POR_NOME
from cargas.executor import CONFIG, Contexto, executar_carga
from cargas.log import configurar


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cargas", nargs="*", help=f"Cargas a rodar (padrão: todas). Opções: {', '.join(POR_NOME)}")
    p.add_argument("--ano", type=int, default=date.today().year)
    p.add_argument("--meses", default="1-12", help="Ex.: 1-11, 3,4,5 ou 11")
    p.add_argument("--tentativas", type=int, default=3)
    p.add_argument("--espera", type=float, default=60.0, help="Segundos entre tentativas")
    p.add_argument("--criar-esquema", action="store_true")
    p.add_argument("--logs", default="logs")
    args = p.parse_args(argv)
    log = configurar(args.logs)

    try:
        meses = parse_meses(args.meses)
        desconhecidas = [c for c in args.cargas if c not in POR_NOME]
        if desconhecidas:
            raise ErroConfiguracao(f"Carga desconhecida: {', '.join(desconhecidas)}")
        url = url_destino()
    except (ErroConfiguracao, ValueError) as erro:
        log.error("CONFIGURACAO %s", erro)
        return CONFIG

    engine = create_engine(url, pool_pre_ping=True)
    log.info("Destino: %s", mascarar_url(url))
    try:
        if args.criar_esquema:
            esquema.criar(engine)
            lote.registrar_fontes(engine, FONTES)
            log.info("Esquema criado e %s fontes registradas.", len(FONTES))
            return 0

        lote.registrar_fontes(engine, FONTES)
        ctx = Contexto(ano=args.ano, meses=meses, pasta=pasta_arquivos(), log=log)
        escolhidas = [POR_NOME[c] for c in args.cargas] if args.cargas else ORDEM
        codigos = [executar_carga(c, engine, ctx, args.tentativas, args.espera) for c in escolhidas]
        falhas = sum(1 for c in codigos if c != 0)
        log.info("FIM cargas=%s falhas=%s", len(codigos), falhas)
        return max(codigos, default=0)
    except ErroConfiguracao as erro:
        log.error("CONFIGURACAO %s", erro)
        return CONFIG
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())

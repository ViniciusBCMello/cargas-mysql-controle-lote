"""Roda uma carga com controle de lote e retentativa.

Cada tentativa abre o seu próprio lote. Erro transitório (banco fora, rede, deadlock) é repetido até
`tentativas` vezes; erro de dados (`ErroDados`) não é, porque repetir não conserta arquivo errado.

Códigos de saída, para o agendador:
    0  todas as cargas terminaram em SUCESSO ou DESCARTADO
    1  alguma carga terminou em FALHA depois das tentativas
    2  erro de configuração (nada foi executado)
"""
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import lote
from .config import ErroConfiguracao
from .leitura import ErroDados

OK, FALHOU, CONFIG = 0, 1, 2


@dataclass
class Contexto:
    ano: int
    meses: list
    pasta: str = "entrada"
    origem_url: str | None = None
    log: object = None
    extra: dict = field(default_factory=dict)


def _resumo(erro: Exception) -> str:
    """Primeira linha da mensagem: drivers de banco anexam o SQL inteiro e os parâmetros."""
    texto = str(erro).strip().splitlines()
    return f"{type(erro).__name__}: {texto[0] if texto else ''}"


def executar_carga(carga, engine, ctx: Contexto, tentativas: int = 3, espera: float = 30.0, dormir=time.sleep) -> int:
    """Executa `carga` (um módulo de `cargas.definicoes`). Devolve 0 ou 1."""
    log = ctx.log
    fonte = carga.FONTE
    nome = fonte["codigo"]
    referencia = f"{nome}_{datetime.now():%Y%m%d_%H%M%S}"

    for tentativa in range(1, tentativas + 1):
        inicio = time.monotonic()
        id_lote = lote.abrir(engine, fonte["id_fonte"], referencia, tentativa)
        log.info("INICIO carga=%s lote=%s tentativa=%s", nome, id_lote, tentativa)
        try:
            resultado = carga.executar(engine, id_lote, ctx)
        except ErroConfiguracao as erro:
            lote.fechar(engine, id_lote, "FALHA", mensagem=f"Configuração: {erro}")
            raise  # o orquestrador encerra com código 2
        except ErroDados as erro:
            lote.fechar(engine, id_lote, "FALHA", mensagem=f"Erro de dados (sem retentativa): {erro}")
            log.error("FALHA carga=%s lote=%s tentativa=%s erro_dados=%s", nome, id_lote, tentativa, erro)
            return FALHOU
        except Exception as erro:  # noqa: BLE001 - qualquer outra coisa é tratada como transitória
            lote.fechar(engine, id_lote, "FALHA", mensagem=_resumo(erro))
            if tentativa < tentativas:
                log.warning("RETENTATIVA carga=%s lote=%s tentativa=%s erro=%s", nome, id_lote, tentativa, _resumo(erro))
                dormir(espera)
                continue
            log.error("FALHA carga=%s lote=%s tentativas=%s erro=%s", nome, id_lote, tentativa, _resumo(erro))
            return FALHOU

        situacao = resultado.situacao
        lote.fechar(engine, id_lote, situacao, resultado)
        duracao = time.monotonic() - inicio
        for linha in resultado.detalhes:
            log.info("  %s", linha)
        for motivo in resultado.descartes:
            log.warning("  descartado: %s", motivo)
        log.info("%s carga=%s lote=%s tentativa=%s recebidas=%s aceitas=%s rejeitadas=%s duplicadas=%s "
                 "substituidas=%s duracao=%.1fs", situacao, nome, id_lote, tentativa, resultado.recebidas,
                 resultado.aceitas, resultado.rejeitadas, resultado.duplicadas, resultado.substituidas, duracao)
        return OK
    return FALHOU  # inalcançável com tentativas >= 1

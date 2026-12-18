"""Controle de lote: cada execução de carga deixa uma linha em `lote_carga`.

A linha abre como EXECUTANDO numa transação própria, antes de qualquer dado ser tocado, e fecha como
SUCESSO, DESCARTADO ou FALHA também numa transação própria. Assim o registro sobrevive mesmo quando a
transação da carga é desfeita.
"""
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import insert, select, update
from sqlalchemy.dialects import mysql, sqlite

from .esquema import fonte_carga, lote_carga


@dataclass
class Resultado:
    """O que uma carga devolve ao executor."""
    recebidas: int = 0
    aceitas: int = 0
    rejeitadas: int = 0
    duplicadas: int = 0
    substituidas: int = 0
    competencias: list = field(default_factory=list)   # competências gravadas
    descartes: list = field(default_factory=list)      # motivo de cada arquivo/mês não gravado
    detalhes: list = field(default_factory=list)       # uma linha de resumo por arquivo/mês
    hash_arquivo: str | None = None

    def somar(self, recebidas=0, aceitas=0, rejeitadas=0, duplicadas=0, substituidas=0):
        self.recebidas += recebidas
        self.aceitas += aceitas
        self.rejeitadas += rejeitadas
        self.duplicadas += duplicadas
        self.substituidas += substituidas

    @property
    def situacao(self) -> str:
        # Nada gravado não é falha: o arquivo veio vazio ou inválido e o mês anterior foi preservado.
        return "SUCESSO" if self.competencias else "DESCARTADO"

    def mensagem(self) -> str:
        partes = list(self.detalhes)
        partes += [f"descartado: {d}" for d in self.descartes]
        return " | ".join(partes) or "Nenhum dado gravado."


def registrar_fontes(engine, fontes: list[dict]) -> None:
    """Insere ou atualiza o catálogo de fontes (idempotente)."""
    with engine.begin() as conn:
        dialeto = mysql if conn.dialect.name == "mysql" else sqlite
        for f in fontes:
            stmt = dialeto.insert(fonte_carga).values(**f)
            if conn.dialect.name == "mysql":
                stmt = stmt.on_duplicate_key_update({k: stmt.inserted[k] for k in f if k != "id_fonte"})
            else:
                stmt = stmt.on_conflict_do_update(
                    index_elements=["id_fonte"], set_={k: stmt.excluded[k] for k in f if k != "id_fonte"})
            conn.execute(stmt)


def abrir(engine, id_fonte: int, referencia: str, tentativa: int = 1) -> int:
    with engine.begin() as conn:
        r = conn.execute(insert(lote_carga).values(
            id_fonte=id_fonte, referencia_execucao=referencia, tentativa=tentativa, situacao="EXECUTANDO",
            iniciado_em=datetime.now(),
        ))
        return int(r.inserted_primary_key[0])


def fechar(engine, id_lote: int, situacao: str, resultado: Resultado | None = None, mensagem: str | None = None):
    r = resultado or Resultado()
    competencia = r.competencias[0] if len(r.competencias) == 1 else None
    with engine.begin() as conn:
        conn.execute(update(lote_carga).where(lote_carga.c.id_lote == id_lote).values(
            situacao=situacao,
            finalizado_em=datetime.now(),
            competencia=competencia,
            total_recebido=r.recebidas,
            total_aceito=r.aceitas,
            total_rejeitado=r.rejeitadas,
            total_duplicado=r.duplicadas,
            hash_arquivo=r.hash_arquivo,
            mensagem=(mensagem if mensagem is not None else r.mensagem())[:60000],
        ))


def situacao(engine, id_lote: int) -> str:
    with engine.connect() as conn:
        return conn.execute(select(lote_carga.c.situacao).where(lote_carga.c.id_lote == id_lote)).scalar_one()

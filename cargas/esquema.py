"""Esquema do banco de destino, definido uma vez só.

As tabelas são criadas a partir deste arquivo tanto no MySQL (produção e demo) quanto no SQLite
(testes). O DDL de MySQL publicado em `schema_mysql.sql` é gerado por:

    python -m cargas.esquema > schema_mysql.sql
"""
from sqlalchemy import (
    BigInteger, Boolean, Column, Date, DateTime, ForeignKey, Index, Integer, MetaData, String, Table, Text,
    UniqueConstraint, func,
)

# SQLite só faz autoincremento em INTEGER PRIMARY KEY; no MySQL o id do lote é BIGINT.
ID_GRANDE = BigInteger().with_variant(Integer(), "sqlite")

SITUACOES = ("EXECUTANDO", "SUCESSO", "FALHA", "DESCARTADO")

metadata = MetaData()

# Catálogo das fontes: de onde vem cada carga. Cada execução aponta para uma fonte.
fonte_carga = Table(
    "fonte_carga", metadata,
    Column("id_fonte", Integer, primary_key=True, autoincrement=False),
    Column("codigo", String(40), nullable=False, unique=True),
    Column("sistema", String(20), nullable=False),        # SQL_SERVER, MYSQL, ARQUIVO, PLANILHA
    Column("objeto_origem", String(200), nullable=False),
    Column("granularidade", String(10), nullable=False),  # DIARIA, MENSAL, EVENTO
    Column("ativa", Boolean, nullable=False, server_default="1"),
)

# Uma linha por execução de carga: abre como EXECUTANDO e fecha como SUCESSO, FALHA ou DESCARTADO.
lote_carga = Table(
    "lote_carga", metadata,
    Column("id_lote", ID_GRANDE, primary_key=True, autoincrement=True),
    Column("id_fonte", Integer, ForeignKey("fonte_carga.id_fonte"), nullable=False),
    Column("competencia", String(6)),                     # preenchida quando a execução cobre um mês só
    Column("tentativa", Integer, nullable=False, server_default="1"),
    Column("iniciado_em", DateTime, nullable=False, server_default=func.now()),
    Column("finalizado_em", DateTime),
    Column("total_recebido", BigInteger),
    Column("total_aceito", BigInteger),
    Column("total_rejeitado", BigInteger),
    Column("total_duplicado", BigInteger),
    Column("situacao", String(12), nullable=False, server_default="EXECUTANDO"),
    Column("hash_arquivo", String(64)),
    Column("referencia_execucao", String(150)),
    Column("mensagem", Text),
    Index("ix_lote_fonte_situacao", "id_fonte", "situacao"),
)

# Desligamentos, uma linha por pessoa. A competência é o mês da data de demissão.
turnover = Table(
    "turnover", metadata,
    Column("id", ID_GRANDE, primary_key=True, autoincrement=True),
    Column("data_demissao", Date, nullable=False),
    Column("matricula", Integer, nullable=False),
    Column("nome", String(50)),
    Column("justa_causa", String(50)),
    Column("centro_custo", String(50)),
    Column("id_lote", BigInteger, nullable=False),
    Index("ix_turnover_data", "data_demissao"),
)

# Absenteísmo consolidado: uma linha por centro de custo e mês, com as horas em segundos.
absenteismo_mensal = Table(
    "absenteismo_mensal", metadata,
    Column("competencia", String(6), primary_key=True),
    Column("centro_custo", String(30), primary_key=True),
    Column("horas_perdidas_seg", BigInteger, nullable=False),
    Column("horas_escaladas_seg", BigInteger, nullable=False),
    Column("horas_just_seg", BigInteger, nullable=False),
    Column("horas_injust_seg", BigInteger, nullable=False),
    Column("dias", Integer, nullable=False),
    Column("arquivo_origem", String(120)),
    Column("id_unidade", Integer),
    Column("id_lote", BigInteger, nullable=False),
)

# Produção diária por centro de custo, vinda do banco de origem (SQL Server em produção).
producao_diaria = Table(
    "producao_diaria", metadata,
    Column("data", Date, primary_key=True),
    Column("centro_custo", String(30), primary_key=True),
    Column("id_unidade", Integer),
    Column("chamadas", Integer, nullable=False),
    Column("tempo_falado_seg", Integer, nullable=False),
    Column("id_lote", BigInteger, nullable=False),
    UniqueConstraint("data", "centro_custo", name="uq_producao_data_cc"),
)


def criar(engine):
    """Cria as tabelas que ainda não existem."""
    metadata.create_all(engine)


if __name__ == "__main__":
    from sqlalchemy.dialects import mysql
    from sqlalchemy.schema import CreateIndex, CreateTable

    print("-- Gerado por: python -m cargas.esquema > schema_mysql.sql")
    for tabela in metadata.sorted_tables:
        ddl = str(CreateTable(tabela).compile(dialect=mysql.dialect())).strip()
        print(ddl + " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n")
        for indice in tabela.indexes:
            print(str(CreateIndex(indice).compile(dialect=mysql.dialect())).strip() + ";\n")

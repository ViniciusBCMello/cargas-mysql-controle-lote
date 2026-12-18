"""As duas formas de gravar no destino.

- substituir: apaga uma faixa (um mês) e insere de novo, na mesma transação. Para fontes que mandam o
  mês inteiro de novo a cada execução (arquivos mensais).
- upsert: insere ou atualiza pela chave. Para fontes que podem trazer linhas novas e corrigidas.
"""
from sqlalchemy import delete, insert
from sqlalchemy.dialects import mysql, sqlite

LOTE_INSERT = 5000


def substituir(conn, tabela, filtro, registros: list[dict]) -> int:
    """Apaga o que `filtro` seleciona e insere `registros`. Devolve quantas linhas foram apagadas.

    Precisa rodar dentro de `engine.begin()`: se o insert falhar, o delete é desfeito junto.
    Nunca chame com `registros` vazio: isso apagaria o mês para gravar nada.
    """
    if not registros:
        raise ValueError("substituir() chamado sem registros: o mês seria apagado para gravar nada.")
    apagadas = conn.execute(delete(tabela).where(filtro)).rowcount
    for i in range(0, len(registros), LOTE_INSERT):
        conn.execute(insert(tabela), registros[i:i + LOTE_INSERT])
    return apagadas


def upsert(conn, tabela, registros: list[dict], chaves: list[str]) -> None:
    """INSERT ... ON DUPLICATE KEY UPDATE (MySQL) ou ON CONFLICT DO UPDATE (SQLite, nos testes)."""
    if not registros:
        return
    atualizar = [c for c in registros[0] if c not in chaves]
    for i in range(0, len(registros), LOTE_INSERT):
        parte = registros[i:i + LOTE_INSERT]
        if conn.dialect.name == "mysql":
            stmt = mysql.insert(tabela)
            stmt = stmt.on_duplicate_key_update({c: stmt.inserted[c] for c in atualizar})
        else:
            stmt = sqlite.insert(tabela)
            stmt = stmt.on_conflict_do_update(index_elements=chaves, set_={c: stmt.excluded[c] for c in atualizar})
        conn.execute(stmt, parte)

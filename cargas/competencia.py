"""Competência (AAAAMM): qual mês uma carga substitui."""
from datetime import date


def parse_meses(valor: str) -> list[int]:
    """'1-3', '3,4,5' ou '11' -> lista ordenada de meses. Mês fora de 1..12 é erro."""
    meses = set()
    for parte in str(valor).split(","):
        parte = parte.strip()
        if not parte:
            continue
        if "-" in parte:
            a, b = (int(x) for x in parte.split("-", 1))
            meses.update(range(a, b + 1))
        else:
            meses.add(int(parte))
    invalidos = sorted(m for m in meses if not 1 <= m <= 12)
    if invalidos or not meses:
        raise ValueError(f"Meses inválidos: {invalidos or valor!r}")
    return sorted(meses)


def competencias(ano: int, meses: list[int]) -> list[str]:
    return [f"{ano:04d}{m:02d}" for m in meses]


def faixa_do_mes(competencia: str) -> tuple[date, date]:
    """'202612' -> (2026-12-01, 2027-01-01). O fim é exclusivo."""
    ano, mes = int(competencia[:4]), int(competencia[4:6])
    inicio = date(ano, mes, 1)
    fim = date(ano + 1, 1, 1) if mes == 12 else date(ano, mes + 1, 1)
    return inicio, fim


def competencia_de(texto_data: str) -> str | None:
    """'2026-01-20T00:00:00' -> '202601'. Texto que não começa com AAAA-MM-DD -> None."""
    t = (texto_data or "").strip()
    if len(t) < 10 or t[4] != "-" or t[7] != "-" or not (t[:4] + t[5:7] + t[8:10]).isdigit():
        return None
    return t[:4] + t[5:7]

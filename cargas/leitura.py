"""Leitura defensiva de arquivos que chegam de fora: encoding, separador, acentos, números e horas."""
import hashlib
import math
import re
from pathlib import Path

import pandas as pd

ENCODINGS = ("utf-8-sig", "latin-1")
INT_MAX = 2_147_483_647  # limite de uma coluna INT


class ErroDados(Exception):
    """Arquivo que nenhuma retentativa conserta (coluna faltando, encoding ilegível). Não é repetido."""


def escolher_encoding(caminho) -> str:
    """Primeiro encoding de ENCODINGS que decodifica o arquivo inteiro."""
    dados = Path(caminho).read_bytes()
    for enc in ENCODINGS:
        try:
            dados.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    raise ErroDados(f"Não foi possível decodificar {Path(caminho).name} com {ENCODINGS}.")


def detectar_separador(caminho, encoding: str) -> str:
    """TAB, ';' ou ',': o que mais aparece no cabeçalho."""
    with open(caminho, encoding=encoding, newline="") as f:
        cabecalho = f.readline()
    contagem = {sep: cabecalho.count(sep) for sep in ("\t", ";", ",")}
    sep = max(contagem, key=contagem.get)
    if contagem[sep] == 0:
        raise ErroDados(f"Separador não identificado no cabeçalho de {Path(caminho).name}.")
    return sep


def abrir_csv(caminho, chunksize: int | None = None):
    """Lê o CSV como texto, sem converter vazio em NaN. Devolve (dados, encoding, separador)."""
    enc = escolher_encoding(caminho)
    sep = detectar_separador(caminho, enc)
    dados = pd.read_csv(caminho, sep=sep, dtype=str, keep_default_na=False, encoding=enc, chunksize=chunksize)
    return dados, enc, sep


def hash_arquivo(caminho) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _vazio(valor) -> bool:
    return valor is None or (isinstance(valor, float) and math.isnan(valor)) or valor is pd.NA


def limpar(valor, tamanho: int | None = None):
    """Vazio/NaN -> None; tira espaços; corta no tamanho da coluna."""
    if _vazio(valor):
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    return texto[:tamanho] if tamanho else texto


def para_int(valor):
    """'123' ou '123.0' -> 123. Vazio, texto inválido ou acima do limite de INT -> None."""
    texto = limpar(valor)
    if texto is None:
        return None
    if texto.endswith(".0"):
        texto = texto[:-2]
    try:
        numero = int(texto)
    except ValueError:
        return None
    return numero if abs(numero) <= INT_MAX else None


def reparar_acentos(valor):
    """Desfaz texto UTF-8 que foi lido como cp1252 ('JosÃ©' -> 'José')."""
    if valor and ("Ã" in valor or "Â" in valor):
        try:
            return valor.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return valor
    return valor


def para_segundos(valor):
    """'HH:MM:SS' -> segundos. Horas podem passar de 24 e o valor pode ter sinal.

    Vazio -> None. Número puro é tratado como segundos. Texto inválido levanta ValueError.
    """
    texto = limpar(valor)
    if texto is None:
        return None
    if ":" in texto:
        negativo = texto.startswith("-")
        partes = texto.lstrip("+-").split(":")
        if len(partes) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p or "0") for p in partes):
            raise ValueError(f"Hora inválida: {texto!r}")
        h = int(partes[0] or 0)
        m = int(partes[1] or 0) if len(partes) > 1 else 0
        s = float(partes[2] or 0) if len(partes) > 2 else 0.0
        total = int(round(h * 3600 + m * 60 + s))
        return -total if negativo else total
    return int(round(float(texto.replace(",", "."))))


def nome_coluna(coluna) -> str:
    """'ponto[DATA]' -> 'DATA'; '[Horas Perdidas]' -> 'Horas Perdidas'. Exportações de BI vêm assim."""
    texto = str(coluna).strip()
    m = re.match(r"^.*\[(.*)\]$", texto)
    return m.group(1).strip() if m else texto

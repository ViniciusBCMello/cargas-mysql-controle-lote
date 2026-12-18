"""Configuração só por variável de ambiente. Nada de host, usuário ou senha no código."""
import os
import urllib.parse


class ErroConfiguracao(Exception):
    """Configuração ausente ou inválida. O executor sai com código 2."""


def url_destino() -> str:
    """URL do banco de destino (MySQL).

    Use DESTINO_URL completa, ou as partes MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD e MYSQL_DB.
    """
    url = os.getenv("DESTINO_URL")
    if url:
        return url
    faltando = [v for v in ("MYSQL_HOST", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DB") if not os.getenv(v)]
    if faltando:
        raise ErroConfiguracao(f"Defina DESTINO_URL ou as variáveis {', '.join(faltando)}.")
    senha = urllib.parse.quote_plus(os.environ["MYSQL_PASSWORD"])
    return (
        f"mysql+pymysql://{os.environ['MYSQL_USER']}:{senha}"
        f"@{os.environ['MYSQL_HOST']}:{os.getenv('MYSQL_PORT', '3306')}/{os.environ['MYSQL_DB']}?charset=utf8mb4"
    )


def url_origem() -> str:
    """URL do banco de origem (SQL Server em produção; SQLite na demo)."""
    url = os.getenv("ORIGEM_URL")
    if not url:
        raise ErroConfiguracao("Defina ORIGEM_URL para a carga que lê do banco de origem.")
    return url


def pasta_arquivos() -> str:
    """Pasta onde chegam os arquivos mensais (CSV)."""
    return os.getenv("ARQUIVOS_DIR", "entrada")


def mascarar_url(url: str) -> str:
    """Esconde a senha de uma URL antes de ela ir para o log."""
    partes = urllib.parse.urlsplit(url)
    if partes.password:
        netloc = partes.netloc.replace(f":{partes.password}@", ":***@")
        return urllib.parse.urlunsplit(partes._replace(netloc=netloc))
    return url

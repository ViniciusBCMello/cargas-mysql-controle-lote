"""Calcula os números da ANALISE_GANHOS.md a partir de evidencia.json. Nenhum número é digitado à mão no texto.

Uso: python -m analise.resumo_evidencia
"""
import json
from pathlib import Path

ARQ = Path(__file__).with_name("evidencia.json")


def calcular(ev: dict) -> dict:
    nov = ev["novembro_completo"]
    execucoes = sum(f["execucoes"] for f in nov)
    sucesso = sum(f["sucesso"] for f in nov)
    falha = sum(f["falha"] for f in nov)
    aceitas = sum(f["aceitas"] for f in nov)
    rejeitadas = sum(f["rejeitadas"] or 0 for f in nov)
    recalculo_nov = next(f for f in nov if f["fonte"] == 9)
    recalculo_dez = next(f for f in ev["dezembro_parcial"]["linhas"] if f["fonte"] == 9)
    dez = ev["dezembro_parcial"]["linhas"]
    return {
        "fontes_cadastradas": ev["fontes_cadastradas"]["total"],
        "fontes_com_carga_em_novembro": len(nov),
        "execucoes_novembro": execucoes,
        "sucesso_novembro": sucesso,
        "falha_novembro": falha,
        "taxa_sucesso_novembro": sucesso / execucoes,
        "linhas_aceitas_novembro": aceitas,
        "linhas_rejeitadas_novembro": rejeitadas,
        "recalculo_execucoes": recalculo_nov["execucoes"] + recalculo_dez["execucoes"],
        "recalculo_falhas": recalculo_nov["falha"] + recalculo_dez["falha"],
        "maior_volume_dezembro": max(f["recebidas"] for f in dez),
        "fontes_acima_de_3_milhoes_dez": sum(f["recebidas"] >= 3_000_000 for f in dez),
        "rejeitadas_maior_fonte_dez": max(f["rejeitadas"] for f in dez),
        "descartados_dez": sum(f["descartado"] for f in dez),
        "alcance": ev["informado_pelo_responsavel"]["funcionarios_com_acesso_ao_portal"],
        "ciclo_min": ev["informado_pelo_responsavel"]["duracao_media_do_ciclo_min"],
    }


def br(n) -> str:
    if isinstance(n, float):
        return f"{n:.1%}".replace(".", ",")
    return f"{n:,}".replace(",", ".")


if __name__ == "__main__":
    r = calcular(json.loads(ARQ.read_text(encoding="utf-8")))
    largura = max(map(len, r))
    for k, v in r.items():
        print(f"{k.ljust(largura)}  {br(v)}")

"""Teste de mutação: planta um erro por vez numa cópia do projeto e confirma que a suíte falha.

Se algum mutante "sobreviver" (a suíte passar com o erro plantado), os testes têm um buraco.

Uso: python -m testes.mutacao
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

MUTANTES = [
    ("Substituição apaga o mês mesmo sem linha válida",
     "cargas/definicoes/turnover.py", "        if not registros:\n", "        if False:\n"),
    ("Substituição não apaga antes de inserir (duplicaria na reexecução)",
     "cargas/destino.py", "apagadas = conn.execute(delete(tabela).where(filtro)).rowcount", "apagadas = 0"),
    ("Faixa de dezembro termina no dia 31 (exclui o próprio dia 31)",
     "cargas/competencia.py", "date(ano + 1, 1, 1) if mes == 12", "date(ano, 12, 31) if mes == 12"),
    ("Linhas duplicadas deixam de ser descartadas",
     "cargas/definicoes/turnover.py", "        if linha in vistos:\n", "        if False:\n"),
    ("Linha de outro mês passa a ser aceita",
     "cargas/definicoes/turnover.py", "competencia_de(data) != competencia or ", "competencia_de(data) is None or "),
    ("Upsert ignora a linha corrigida na origem",
     "cargas/destino.py",
     "stmt = stmt.on_conflict_do_update(index_elements=chaves, set_={c: stmt.excluded[c] for c in atualizar})",
     "stmt = stmt.on_conflict_do_nothing(index_elements=chaves)"),
    ("Dias com registro deixam de ser contados",
     "cargas/definicoes/absenteismo.py", "            reg[4].add(data)\n", ""),
    ("Hora negativa vira positiva",
     "cargas/leitura.py", "return -total if negativo else total", "return total"),
    ("Erro de dados passa a ser repetido",
     "cargas/executor.py", "            return FALHOU\n        except Exception", "            continue\n        except Exception"),
    ("Retentativa não espera entre tentativas",
     "cargas/executor.py", "                dormir(espera)\n", ""),
]


def copiar_projeto(destino: Path):
    ignorar = shutil.ignore_patterns(".venv", "__pycache__", "logs", "entrada", "*.db", ".git")
    shutil.copytree(RAIZ, destino, ignore=ignorar)


def main() -> int:
    sobreviventes = []
    for descricao, arquivo, antes, depois in MUTANTES:
        with tempfile.TemporaryDirectory(prefix="mutante_") as tmp:
            copia = Path(tmp) / "projeto"
            copiar_projeto(copia)
            alvo = copia / arquivo
            texto = alvo.read_text(encoding="utf-8")
            if texto.count(antes) != 1:
                print(f"ERRO  mutante não aplicável (trecho não encontrado uma única vez): {descricao}")
                return 2
            alvo.write_text(texto.replace(antes, depois), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "testes", "-t", "."],
                               cwd=copia, capture_output=True, text=True, encoding="utf-8", errors="replace")
            morto = r.returncode != 0
            print(f"{'morto      ' if morto else 'SOBREVIVEU '} {descricao}")
            if not morto:
                sobreviventes.append(descricao)
    print(f"\n{len(MUTANTES) - len(sobreviventes)} de {len(MUTANTES)} mutantes detectados pelos testes.")
    return 1 if sobreviventes else 0


if __name__ == "__main__":
    sys.exit(main())

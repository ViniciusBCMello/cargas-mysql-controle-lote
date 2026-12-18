# Cargas para MySQL com controle de lote: dados da operação que passaram a chegar a quem trabalha nela

> Estudo de caso de dados. Código e dados desta pasta são uma **versão pública e higienizada**:
> nomes, caminhos e dados reais foram substituídos por equivalentes genéricos ou fictícios.

| | |
|---|---|
| **Pilar** | Dados |
| **Stack** | Python, SQLAlchemy, pandas, MySQL 8.4, SQL Server (origem), Docker (demo) |
| **Meu papel** | [o que foi seu: levantamento, modelagem, desenvolvimento, implantação, sustentação] |
| **Período** | [mês/ano – mês/ano] |
| **Status** | [em produção / encerrado / em andamento] |

## Contexto
A equipe Frentes Digitais, ligada à diretoria de TI, desenvolve as ferramentas do portal corporativo, onde
ficam treinamentos, sistemas de folga, RH e integração. Uma dessas frentes era levar ao operador, na própria
estação de trabalho, os dados que dizem respeito a ele, e dar à gestão ferramentas de feedback e de controle
da operação. Esses dados estavam espalhados em SQL Server, planilhas exportadas e arquivos mensais, fora do
alcance de qualquer aplicação. Estas cargas levam tudo para um MySQL único, todo dia, com rastreio de cada
execução.

O portal e as ferramentas são um projeto à parte (segunda fase deste portfólio). Este repositório trata das cargas.

## Desafio
- **20 fontes** de quatro tipos (SQL Server, MySQL, planilhas, arquivos), com granularidade diária, mensal ou
  por evento, e tabelas de **milhões de linhas por mês**.
- Arquivos chegam com codificações diferentes, separadores diferentes, acentos corrompidos, cabeçalho
  ilegível, duplicatas, linhas de outro mês e horas no formato `HH:MM:SS` acima de 24 h e com sinal.
- O agendador só enxerga o **código de saída**. Falha silenciosa vira painel desatualizado sem ninguém saber.
- Recarregar um mês não pode duplicar linhas. Um arquivo vazio ou ruim não pode apagar o mês que já está no banco.
- Uma queda de rede no meio da carga não pode deixar a tabela pela metade.

## Solução
```mermaid
flowchart LR
    A[Agendador<br/>executar.py] --> B[executor<br/>lote por tentativa, retentativa, código de saída]
    B --> C1[producao<br/>SQL Server → upsert]
    B --> C2[turnover<br/>CSV mensal → substitui o mês]
    B --> C3[absenteismo<br/>CSV diário → consolida por centro de custo]
    C1 & C2 & C3 --> D[(MySQL<br/>tabelas de dados)]
    B --> E[(lote_carga<br/>situação e contagens de cada execução)]
    E --> F[analise/relatorio_lotes.py]
    D --> G[Ferramentas do portal<br/>e outros projetos]
```

Cada execução de cada fonte abre um **lote** na tabela `lote_carga`, numa transação própria, e o fecha
com a situação final e as contagens:

| Situação | Quando |
|---|---|
| `SUCESSO` | Ao menos uma competência gravada |
| `DESCARTADO` | Rodou sem erro, mas não havia linha válida. Nada foi apagado |
| `FALHA` | Erro. A mensagem fica no lote. Erro transitório gera nova tentativa, com novo lote |

## Funcionalidades principais
- **Controle de lote:** cada tentativa tem o seu lote com início, fim, recebidas, aceitas, rejeitadas e
  duplicadas, hash do arquivo e mensagem. Dá para responder "o que rodou ontem e quanto carregou" com uma consulta.
- **Retentativa automática** para erro transitório (banco fora, rede, deadlock), com espera configurável.
  Erro de dados (coluna faltando) **não** é repetido: repetir não conserta arquivo.
- **Substituição por competência numa transação:** `DELETE` do mês + `INSERT`. Se cair no meio, o banco volta
  ao estado anterior. Mês sem linha válida não é tocado.
- **Upsert pela chave natural** para fontes de banco: linha corrigida na origem é atualizada, nunca duplicada.
- **Leitura robusta de CSV:** escolhe a codificação (UTF-8 com BOM, latin-1), detecta o separador, repara
  acento corrompido, lê colunas por posição quando o cabeçalho não é confiável, aceita nomes de coluna
  exportados de BI (`tabela[COLUNA]`), lê em blocos arquivos de milhões de linhas.
- **Validação linha a linha:** data fora da competência, matrícula inválida, número acima do limite de `INT`,
  hora ilegível e duplicata são rejeitados e contados.
- **Consolidação do absenteísmo** por centro de custo, com a unidade mais frequente daquele centro na produção.
- **Códigos de saída para o agendador:** `0` ok, `1` alguma carga falhou, `2` configuração.
- **Configuração só por variável de ambiente.** Senha nunca vai para o log.

## Decisões de projeto
| Decisão | Por quê |
|---|---|
| Lote aberto e fechado em transações próprias | Se a carga falhar, o lote continua lá com `FALHA` e a mensagem. Na mesma transação dos dados, o rollback apagaria o registro da falha. |
| Um lote por tentativa, não por execução | A tabela mostra que houve falha e recuperação. Com um lote só, a falha some do histórico. |
| `DESCARTADO` em vez de apagar o mês | Arquivo vazio ou corrompido é comum. Apagar o mês para gravar zero linhas deixaria o painel em branco. |
| Substituir o mês, não fazer upsert, para arquivos | Arquivo mensal é a verdade do mês: uma linha removida na origem precisa sumir do banco. Upsert nunca apaga. |
| Upsert para fontes de banco | A origem é consultada por faixa e corrigida aos poucos. Substituir o mês todo a cada execução seria caro e abriria uma janela sem dados. |
| `ErroDados` separado de erro transitório | Retentativa em arquivo errado só gasta tempo e esconde a causa no meio de três falhas iguais. |
| Colunas por posição no turnover | O cabeçalho chega com acento corrompido e muda de grafia. A ordem das colunas não muda. |
| Upsert com SQL de cada banco | MySQL usa `ON DUPLICATE KEY UPDATE`, SQLite usa `ON CONFLICT`. A mesma função serve aos testes e à produção. |
| Testes em SQLite, demo em MySQL real | Os testes rodam em segundos sem nada instalado. A demo `--mysql` prova no motor de produção. |

## Estrutura do projeto
```
cargas-mysql-controle-lote/
├── executar.py                orquestrador: cargas em ordem, retentativa, código de saída 0/1/2
├── demo_cargas.py             demo ponta a ponta com asserts (SQLite ou --mysql no Docker)
├── gerar_dados.py             dados fictícios com defeitos plantados + gabarito independente
├── schema_mysql.sql           DDL do MySQL, gerado de cargas/esquema.py
├── cargas/
│   ├── esquema.py             tabelas: catálogo de fontes, lote, turnover, absenteísmo, produção
│   ├── executor.py            lote por tentativa, retentativa, marcadores de log
│   ├── lote.py                abrir/fechar lote, resultado e contagens, catálogo de fontes
│   ├── destino.py             substituição por filtro numa transação; upsert MySQL/SQLite
│   ├── leitura.py             encoding, separador, acentos, horas, inteiros
│   ├── competencia.py         meses, faixas de datas
│   ├── config.py              variáveis de ambiente, URL mascarada
│   ├── log.py                 log diário em arquivo e console
│   └── definicoes/            uma carga por arquivo
│       ├── producao.py            banco de origem → upsert
│       ├── turnover.py            CSV mensal → substitui o mês
│       └── absenteismo.py         CSV diário → consolida por centro de custo
├── analise/
│   ├── relatorio_lotes.py     resumo da tabela de lote (mês, fonte, situação, linhas)
│   ├── evidencia.json         agregados da tabela de lote em produção (anonimizados)
│   └── resumo_evidencia.py    números da ANALISE_GANHOS.md
├── docker/docker-compose.yml  MySQL 8.4 para rodar o orquestrador à mão
└── testes/                    unittest (31 testes) + mutacao.py (10 mutantes)
```

## Execução do projeto
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m unittest discover -s testes -t .     # 31 testes, SQLite, sem nada instalado
python -m testes.mutacao                       # planta 10 erros e confirma que os testes pegam
python demo_cargas.py                          # demo com destino SQLite
python demo_cargas.py --mysql                  # demo contra MySQL 8.4 num contêiner descartável
```

Para rodar o orquestrador à mão contra o MySQL do `docker-compose`:
```powershell
$env:MYSQL_ROOT_PASSWORD = "<escolha uma>"
docker compose -f docker\docker-compose.yml up -d
python gerar_dados.py --pasta entrada --origem origem_demo.db
$env:DESTINO_URL = "mysql+pymysql://root:$($env:MYSQL_ROOT_PASSWORD)@127.0.0.1:3306/indicadores?charset=utf8mb4"
$env:ORIGEM_URL = "sqlite:///origem_demo.db"
python executar.py --criar-esquema
python executar.py --ano 2026 --meses 10-12
python -m analise.relatorio_lotes
```

Em produção: defina as variáveis do `.env.example` para o usuário da tarefa agendada e agende
`python executar.py`. `ORIGEM_URL` aponta para o SQL Server (`mssql+pyodbc://...`).

## Saída esperada
A demo termina com `OK: todos os cenários conferidos.`. O log de cada execução:

```
INICIO carga=TURNOVER lote=2 tentativa=1
  202611: 55 lidas, 51 gravadas, 2 rejeitadas, 2 duplicadas, 1 nomes cortados (substituiu 0; latin-1, separador ',')
SUCESSO carga=TURNOVER lote=2 tentativa=1 recebidas=165 aceitas=153 rejeitadas=6 duplicadas=6 substituidas=0 duracao=0.0s
RETENTATIVA carga=PRODUCAO_DIARIA lote=8 tentativa=1 erro=OperationalError: (sqlite3.OperationalError) no such table: base_producao
```

E o resumo da tabela de lote (`python -m analise.relatorio_lotes`):
```
mes      fonte            execucoes  sucesso  falha  descartado  recebidas  aceitas  rejeitadas
2026-12  ABSENTEISMO      3          2        1      0           4284       4266     18
2026-12  PRODUCAO_DIARIA  4          3        1      0           2502       2484     18
2026-12  TURNOVER         3          2        0      1           330        306      12
```

## Resultado
O ganho não é tempo economizado: antes das cargas, esses dados não chegavam a quem precisava deles. Detalhes
e limitações estão em [ANALISE_GANHOS.md](ANALISE_GANHOS.md).

- **[evidência]** Novembro de 2026: 17 fontes, 183 execuções, 96,7% com sucesso, 2,85 milhões de linhas aceitas.
- **[evidência]** Em dezembro, duas fontes passaram de 3 milhões de linhas recebidas no mês.
- **[informado]** Ciclo completo de cerca de 40 minutos, sem intervenção, com reexecução automática em caso de erro.
- **[informado]** Cerca de 15 mil funcionários com acesso ao portal que consome essas tabelas.

## Evolução em relação à versão em produção
O que existe só nesta versão pública:

| Em produção | Aqui |
|---|---|
| 12 scripts de carga, cada um com a sua cópia de conexão, leitura, log e gravação | Um núcleo (`cargas/`) e um arquivo curto por carga em `definicoes/` |
| Credencial do banco escrita em cada script | Só variáveis de ambiente. A URL vai mascarada para o log |
| Sem orquestrador: cada script agendado separadamente | `executar.py` roda as cargas em ordem e devolve um código de saída único |
| Controle de lote em parte das cargas (o turnover não tinha) | Todas as cargas passam pelo mesmo executor e têm lote |
| Sem testes | 31 testes, teste de mutação e demo contra MySQL real |

## Manutenção
| Tipo | Descrição |
|------|-----------|
| Nova fonte | Criar um arquivo em `cargas/definicoes/` com `FONTE` e `executar(engine, id_lote, ctx)`, e incluí-lo em `ORDEM` |
| Coluna nova no arquivo | Ajustar `COLUNAS` (turnover) ou `ORIGEM` (absenteísmo). Coluna faltando vira `FALHA` sem retentativa, com o nome da coluna na mensagem |
| Tabela nova no destino | Declarar em `cargas/esquema.py` e regenerar `schema_mysql.sql` |
| Origem lenta ou instável | `--tentativas` e `--espera` no agendamento |
| Investigar uma carga | Consultar `lote_carga` pela fonte e situação; a mensagem tem a primeira linha do erro |

## O que eu faria hoje
- Alerta ativo (e-mail ou chat) quando uma fonte termina em `FALHA` depois das tentativas, em vez de depender
  de alguém olhar a tabela de lote.
- Gravar as linhas rejeitadas numa tabela de quarentena, com o motivo, para a área de origem corrigir.
- Registrar o atraso de cada fonte (última carga com sucesso) e expor isso nas próprias ferramentas do portal.
- Rodar a demo `--mysql` num pipeline de CI a cada alteração.

## Fora do recorte público
Nomes de sistemas, servidores, tabelas e fontes, o código original e o portal (projeto à parte) foram
omitidos ou substituídos por equivalentes fictícios.

> Os testes usam SQLite: validam a lógica (transação, substituição, upsert, lote), não o MySQL. O motor real
> é exercitado pela demo `--mysql`. A origem SQL Server é simulada por SQLite em ambos.

## Responsável
- Desenvolvedor: Vinicius Mello
- Última revisão: 18/12/2026

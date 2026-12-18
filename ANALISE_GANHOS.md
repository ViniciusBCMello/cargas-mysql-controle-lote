# Análise de ganhos

Este caso não se mede em horas economizadas. Antes das cargas, esses dados **não chegavam** a quem
precisava deles: não havia processo manual a substituir, porque nenhuma rotina manual dava conta de
milhões de linhas por mês, vindas de quatro tipos de sistema, todo dia. O ganho é o que passou a existir
depois: dados confiáveis e atualizados num banco único, consumidos por ferramentas do portal corporativo.

Por isso esta análise tem quatro blocos: confiabilidade, volume, alcance e ferramentas viabilizadas. Os números
vêm de [`analise/evidencia.json`](analise/evidencia.json) e são calculados por
[`analise/resumo_evidencia.py`](analise/resumo_evidencia.py). Nenhum número deste texto foi digitado à mão.

Legenda: **[evidência]** = medido na tabela de lote da versão em produção.
**[informado]** = informado pelo responsável, sem medição neste repositório.

## 1. Confiabilidade [evidência]

A tabela de lote registra cada execução de cada fonte: início, fim, situação e contagens. Ela está em uso desde
12/11/2026. Novembro é o único mês completo no recorte.

| Novembro de 2026 | |
|---|---|
| Fontes cadastradas no catálogo | 20 (9 SQL Server, 8 planilhas, 2 MySQL, 1 arquivo) |
| Fontes com carga no mês | 17 |
| Execuções concluídas | 183 |
| Terminaram em sucesso | 177 (96,7%) |
| Terminaram em falha | 6 |
| Linhas aceitas no mês | 2.853.666 |
| Linhas rejeitadas na validação | 1.602 |

- As 6 falhas ficaram registradas com a mensagem de erro, sem lote preso em "executando". A retentativa
  automática repete a carga depois de uma falha transitória. A demo deste repositório reproduz isso no cenário 5.
- A fonte de recálculo roda várias vezes por dia: foram 299 execuções entre novembro e dezembro, com 6 falhas.
  Nessa fonte, "aceitas" pode passar de "recebidas" porque o recálculo reprocessa linhas já gravadas. Isso é
  esperado e não indica erro.
- Linha rejeitada não some: o lote registra quantas foram.

## 2. Volume [evidência, dezembro parcial]

O recorte de dezembro não cobre todas as fontes (veja Limitações). Mesmo parcial, ele mostra a escala:

- 2 fontes passaram de 3 milhões de linhas recebidas no mês; a maior recebeu 3.164.904.
- Numa única fonte, 183.236 linhas foram rejeitadas na validação. Elas não entraram no banco e ficaram
  contadas no lote.
- 8 execuções terminaram como **descartadas**: rodaram, não acharam linha válida para gravar e **não apagaram**
  o mês que já estava no banco.

## 3. Alcance [informado]

- A empresa tem cerca de **15 mil funcionários com acesso ao portal corporativo**. Nem todos veem todas as
  ferramentas: o acesso depende do perfil.
- O ciclo completo das cargas leva em média **40 minutos** e roda sem intervenção, com reexecução automática
  em caso de erro.
- As tabelas carregadas alimentam vários projetos além do painel de indicadores do operador. Não existe
  inventário completo desses consumidores, então o alcance acima é um teto, não uma contagem.

## 4. Ferramentas viabilizadas

Desenvolvidas pela equipe Frentes Digitais, ligada à diretoria de TI. As ferramentas ficam no portal
corporativo, junto com treinamentos e os sistemas de folga, RH e integração. O portal é um projeto à parte
(segunda fase deste portfólio) e aqui só é citado.

| Público | O que passou a existir |
|---|---|
| Operador, na própria estação de trabalho | Consulta aos dados que dizem respeito a ele próprio, que antes não podiam ser consumidos |
| Gestão | Ferramentas de feedback e de controle da operação alimentadas pelas mesmas tabelas |
| Outros projetos internos | Bases prontas no MySQL, sem que cada projeto precise se conectar à origem |

Não há número de "horas economizadas" porque não havia rotina manual equivalente. Inventar esse número seria
pior do que não ter.

## Limitações

- A tabela de lote existe desde 12/11/2026. Não há medição anterior a essa data para comparar.
- O recorte de dezembro foi tirado de uma imagem cortada e não cobre todas as fontes. Ele é usado só nos
  destaques de volume, nunca em totais.
- Alcance (15 mil) e duração do ciclo (40 min) são informados, não medidos aqui.
- Os nomes de fontes, sistemas e tabelas foram trocados por números. As contagens são as reais.

## Como reproduzir

```powershell
python -m analise.resumo_evidencia        # números desta página
python -m analise.relatorio_lotes         # mesma consulta, contra o seu banco (DESTINO_URL)
```

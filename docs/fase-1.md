# Fase 1 — Carga histórica em DuckDB + Parquet

- **Autor:** Davi Gama dos Santos
- **Versão:** 0.2.0
- **Última atualização:** 25/12/2026

## Objetivo

Carregar todas as edições de Interlagos num banco único: as de 2018 em diante com telemetria, pelo FastF1, e as anteriores pela Jolpica. A carga pode ser repetida sem duplicar nada, que é a base do daemon da Fase 5.

## Como rodar

```bash
python -m interlagos_pitwall.fase1
```

A carga segue quatro etapas:

1. **FastF1 (2018 em diante):** evento, sessões, pilotos, resultados, voltas e clima no banco; telemetria do carro e posição x/y em Parquet. Com o cache da Fase 0, leva poucos minutos.
2. **OpenF1:** completa as sessões que o FastF1 trouxe sem voltas. Isso vale para as Sprints de 2023 e 2024; a de 2021 fica sem voltas, porque o OpenF1 começa em 2023.
3. **Jolpica (até 2017):** resultados de todas as edições em Interlagos (1973–1977, 1979–1980 e 1990–2017).
4. **Validação:** compara as voltas gravadas com o número de voltas do resultado oficial de cada piloto.

Opções:

| Opção | Efeito |
| --- | --- |
| `--voltas-historicas` | Inclui os tempos de volta de 1996 a 2017 (Jolpica) |
| `--sem-historico` | Pula as edições anteriores a 2018 |
| `--sem-openf1` | Não completa as sessões sem voltas |
| `--de 2026 --ate 2026` | Limita os anos do FastF1 |
| `--refazer` | Carrega de novo sessões que já estão no banco |
| `--login` | Deixa o FastF1 pedir a conta F1 (não foi necessário na Fase 0) |

Sessões já carregadas com situação `ok` são puladas. As que ficaram `vazio`, `parcial` ou `erro` são tentadas de novo a cada execução.

### Limite da Jolpica

O FastF1 limita a Jolpica a 200 chamadas por hora. Os resultados históricos usam cerca de 10 chamadas. Os tempos de volta de 1996 a 2017 usam cerca de 15 chamadas por corrida, umas 330 no total. Quando o limite chega, a corrida fica `pendente` e a carga para. Rode `--voltas-historicas` de novo depois de uma hora: ela continua de onde parou.

## O que fica onde

Banco `data/pitwall.duckdb`:

| Tabela | Conteúdo |
| --- | --- |
| `circuito` | Interlagos (4.309 m) |
| `evento` | Uma linha por edição, com era de regulamento |
| `sessao` | Sessões do fim de semana, com condição da pista (seca, mista, molhada) e temperaturas médias |
| `participacao` | Pilotos e equipes de cada edição |
| `resultado` | Posição, grid, voltas, status (motivo de abandono) e pontos |
| `volta` | Tempo, setores, pneu, stint, box, status da pista e velocidades; coluna `fonte` indica FastF1, OpenF1 ou Jolpica |
| `clima` | Medições de clima ao longo de cada sessão |
| `ingestao` | Situação de cada sessão por fonte, com data da coleta e checksum |
| `minissetor`, `tempo_minissetor` | Vazias; preenchidas na Fase 3 |
| `limite_elemento`, `uso_elemento`, `penalidade` | Vazias; preenchidas na Fase 4 |

Telemetria em `data/telemetria/<ano>/<sessão>/`:

- `carro.parquet`: velocidade, rpm, marcha, acelerador, freio e DRS, por instante da sessão.
- `posicao.parquet`: posição x, y e z na pista.

Só entram os pilotos do resultado da sessão; carros de segurança e de resgate ficam de fora. No banco, as visões `telemetria_carro` e `telemetria_posicao` leem esses arquivos direto.

Relatórios em `data/relatorios/`: `fase1_validacao.csv` (uma linha por piloto e sessão) e `fase1_resumo.md`.

## Consultas de exemplo

```python
import duckdb

con = duckdb.connect("data/pitwall.duckdb", read_only=True)

# Melhor volta da classificação em cada edição
con.sql("""
    SELECT e.ano, MIN(v.tempo_s) AS melhor_volta_s
    FROM volta v
    JOIN sessao s USING (sessao_id)
    JOIN evento e USING (evento_id)
    WHERE s.nome = 'Qualifying' AND NOT COALESCE(v.apagada, false)
    GROUP BY e.ano ORDER BY e.ano
""").show()

# Motivos de abandono nas corridas em Interlagos
con.sql("""
    SELECT r.status, COUNT(*) AS casos
    FROM resultado r JOIN sessao s USING (sessao_id)
    WHERE s.nome = 'Race' AND r.status <> 'Finished'
      AND r.status NOT LIKE '+%' AND r.status <> 'Lapped'
    GROUP BY r.status ORDER BY casos DESC
""").show()

# Velocidade máxima na corrida, por ano
con.sql("""
    SELECT split_part(sessao_id, '-', 1) AS ano, MAX(velocidade) AS vel_max_kmh
    FROM telemetria_carro
    WHERE sessao_id LIKE '%-race'
    GROUP BY ano ORDER BY ano
""").show()
```

## Critério de aceite

- As oito edições com telemetria carregadas, com as situações iguais às da Fase 0 ou melhores.
- As Sprints de 2023 e 2024 com voltas pelo OpenF1.
- Na validação, os pilotos de corrida e Sprint com as voltas iguais às do resultado oficial. Diferenças ficam listadas em `fase1_validacao.csv` para análise.

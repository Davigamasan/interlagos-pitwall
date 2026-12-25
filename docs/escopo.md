# Escopo — DNA de Interlagos: F1 em várias temporadas

- **Autor:** Davi Gama dos Santos
- **Versão do escopo:** 0.3
- **Última atualização:** 25/12/2026 (banco definido: DuckDB + Parquet)

## Objetivo

Analisar só a F1 e só Interlagos: o GP disputado no circuito em cada temporada. A telemetria desenha o mapa de calor do traçado; tempos, pneus e uso de peças formam o "DNA" de cada carro e o módulo de desgaste. Um daemon coleta sozinho as próximas edições, de 2027 em diante.

Perguntas que o sistema responde:

- Como o mesmo traçado foi percorrido em cada era de regulamento (2018–2021, 2022–2025 e 2026 em diante)?
- Em que trechos de Interlagos os carros de 2026 ganham ou perdem tempo para os de anos anteriores?
- Quanto cada composto de pneu degrada por volta, em cada edição?
- Com quantos elementos da unidade de potência cada piloto chegou a Interlagos, e quando a troca virou punição no grid?
- Quais componentes mais causaram abandonos em Interlagos, edição a edição?

## Dentro e fora

**Dentro**

- Telemetria, voltas, pneus e clima das edições de 2018 a 2026, e das seguintes conforme acontecem.
- Resultados e tempos de volta das edições anteriores em Interlagos, para séries históricas.
- Elementos da unidade de potência com que cada piloto chegou ao GP, trocas no fim de semana e punições no grid.
- Abandonos por causa nas edições de Interlagos.
- Daemon que coleta cada edição nova, de 2027 a 2030 e depois.

**Fora**

- Outros circuitos e outras categorias, como WEC e F4.
- Desgaste medido de freios, suspensão e câmbio: esses dados não são públicos.
- Dados ao vivo durante a sessão, que exigem assinatura paga.
- Previsão de resultados.

## Temporadas com dados

| Período | O que existe | Fonte |
| --- | --- | --- |
| 2027 em diante | O mesmo que em 2026, coletado pelo daemon (contrato de Interlagos até 2035) | Daemon |
| 2023–2026 | Telemetria e voltas em duas fontes independentes | FastF1 e OpenF1 |
| 2018–2022 | Telemetria, voltas, setores, pneus e clima | FastF1 |
| 1996–2017 | Tempos de volta e resultados | Jolpica |
| 1973–1995 | Resultados das edições em Interlagos (1973–1977, 1979–1980 e de 1990 em diante) | Jolpica |

Edições de Interlagos com telemetria: 2018, 2019 e 2021 a 2026 (não houve GP em 2020).

## Módulo de desgaste

| Item | Dado público | Como vira métrica |
| --- | --- | --- |
| Pneus | Composto, idade em voltas, stint | Degradação em s/volta, corrigida pelo combustível |
| Unidade de potência | Contagem acumulada de elementos por piloto (relatório da FIA) | Elementos usados ao chegar a Interlagos, trocas e punições |
| Câmbio | Conjuntos usados, com limite por temporada (até 2025) | Trocas por piloto e punições |
| Confiabilidade | Motivo de cada abandono | Abandonos por componente e por equipe |
| Esforço mecânico | Telemetria | Trocas de marcha, % de acelerador pleno, frenagens fortes (carga, não desgaste) |

Os tipos de elemento mudam com o regulamento: até 2025 havia MGU-H; em 2026 ele saiu e entrou o PU-ANC. Por isso os limites ficam guardados por ano, e não em colunas fixas.

## Fases

0. Viabilidade: carga das edições 2018–2026 e extração do relatório de PU da FIA.
1. Carga histórica em DuckDB + Parquet (decidido na Fase 0).
2. Mapa de calor e volta fantasma entre anos.
3. DNA por temporada e por era.
4. Módulo de desgaste.
5. Daemon de coleta automática.
6. Painel integrado.

## Principais riscos

- O live timing da F1, base do FastF1, não é oficial e pode mudar: OpenF1 e cópia bruta local como plano B.
- Poucas edições com telemetria (8 até 2026): cada gráfico mostra o número de casos.
- Clima e combustível diferentes entre anos: comparar só voltas secas e corrigir pelo combustível.

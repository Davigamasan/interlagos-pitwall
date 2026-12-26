# interlagos-pitwall

Mapa de calor, DNA dos carros e desgaste de peças da F1 em Interlagos, de 2018 em diante, com coleta automática das próximas edições.

- **Autor:** Davi Gama dos Santos
- **Versão:** 0.2.0 (Fase 1: carga histórica)
- **Última atualização:** 25/12/2026

## Sobre o projeto

O projeto analisa só a F1 e só o Autódromo José Carlos Pace (Interlagos): o GP do Brasil de 2018 e 2019 e o GP de São Paulo de 2021 em diante (não houve GP em 2020). Ele tem quatro partes:

1. **Mapa de calor** do traçado, colorido por velocidade, marcha, acelerador ou freio, com volta fantasma entre anos.
2. **DNA dos carros** por temporada e por era de regulamento (2018–2021, 2022–2025, 2026 em diante).
3. **Desgaste** a partir de sinais públicos: degradação de pneus, uso de elementos da unidade de potência, câmbio (até 2025), abandonos e esforço mecânico.
4. **Daemon** que coleta sozinho cada nova edição do GP, de 2027 em diante.

O escopo completo está em [docs/escopo.md](docs/escopo.md).

## Fontes de dados

| Fonte | O que traz | Período |
| --- | --- | --- |
| [FastF1](https://github.com/theOehrly/Fast-F1) | Telemetria, voltas, setores, pneus e clima | 2018 em diante |
| [OpenF1](https://openf1.org/docs) | Telemetria e voltas, para conferência cruzada | 2023 em diante |
| [Jolpica](https://github.com/jolpica/jolpica-f1) | Resultados, tempos de volta e motivo de abandono | Edições de Interlagos desde 1973 |
| Documentos da FIA | Elementos da unidade de potência usados por piloto | A cada GP |

## Estrutura do repositório

```
interlagos-pitwall/
├── docs/                    # escopo e notas de cada fase
├── src/interlagos_pitwall/  # código do projeto
│   ├── config.py            # caminhos, eras de regulamento, siglas de elementos
│   ├── edicoes.py           # localiza o GP em Interlagos no calendário de cada ano
│   ├── volume.py            # mede voltas, telemetria e tamanho em Parquet
│   ├── fase0.py             # roda a Fase 0 e gera o relatório
│   ├── fia_pu.py            # extrai o relatório de PU da FIA (PDF)
│   ├── banco.py             # esquema DuckDB e gravação sem duplicar
│   ├── carga_fastf1.py      # edições de 2018 em diante, com telemetria em Parquet
│   ├── openf1.py            # completa as sessões sem voltas (Sprints 2023 e 2024)
│   ├── historico.py         # edições até 2017 pela Jolpica
│   ├── validacao.py         # voltas no banco x resultado oficial
│   └── fase1.py             # roda a Fase 1
├── tests/                   # testes automatizados (pytest)
├── data/                    # dados baixados (fora do Git)
└── pyproject.toml           # dependências e metadados
```

## Instalação

Requer Python 3.10 ou mais novo.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux ou macOS
source .venv/bin/activate

pip install -e ".[dev]"
pytest
```

Os dados ficam em `data/`, que não vai para o Git. Para usar outra pasta, defina a variável de ambiente `INTERLAGOS_DADOS`.

## Fase 0: como rodar

```bash
# Carga das edições de 2018 a 2026, com relatório em data/relatorios/
python -m interlagos_pitwall.fase0 --de 2018 --ate 2026

# Extração do relatório de PU da FIA baixado em PDF
python -m interlagos_pitwall.fia_pu caminho/do/relatorio.pdf --ano 2025
```

O passo a passo e a nota de decisão estão em [docs/fase-0.md](docs/fase-0.md).

## Fase 1: como rodar

```bash
# Carga de todas as edições no banco data/pitwall.duckdb
python -m interlagos_pitwall.fase1

# Inclui os tempos de volta de 1996 a 2017 (rodar de novo após 1 hora se a Jolpica limitar)
python -m interlagos_pitwall.fase1 --voltas-historicas
```

Tabelas, opções e consultas de exemplo em [docs/fase-1.md](docs/fase-1.md).

## Fases

| Fase | Entrega | Situação |
| --- | --- | --- |
| 0 | Viabilidade: carga das edições 2018–2026 e extração do relatório de PU da FIA | Concluída (falta testar o extrator de PU com um PDF real) |
| 1 | Carga histórica em DuckDB + Parquet | Código pronto; falta rodar com dados reais |
| 2 | Mapa de calor e volta fantasma | A fazer |
| 3 | DNA por temporada e por era | A fazer |
| 4 | Módulo de desgaste | A fazer |
| 5 | Daemon de coleta automática | A fazer |
| 6 | Painel integrado | A fazer |

## Aviso

Projeto independente e sem fins comerciais, sem ligação com a Formula One Group ou a FIA. FastF1 e OpenF1 são projetos não oficiais.

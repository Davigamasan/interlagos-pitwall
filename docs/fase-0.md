# Fase 0 — Viabilidade

- **Autor:** Davi Gama dos Santos
- **Versão:** 0.1.1
- **Última atualização:** 25/12/2026

## Objetivo

A Fase 0 responde três perguntas antes de montar o banco e o daemon:

1. Todas as edições de Interlagos de 2018 a 2026 carregam com voltas, telemetria e posição x/y?
2. Quanto espaço ocupa uma edição em Parquet comprimido?
3. O relatório de elementos da unidade de potência da FIA pode ser extraído automaticamente?

## Como rodar a carga

```bash
python -m interlagos_pitwall.fase0 --de 2018 --ate 2026
```

- A primeira execução baixa cada sessão e pode levar alguns minutos por sessão. O FastF1 guarda tudo em `data/cache_fastf1/`, e as execuções seguintes são rápidas.
- `--sessoes Qualifying Race` limita às sessões citadas (o padrão é o fim de semana inteiro).
- `--salvar-brutos` grava a cópia bruta de cada sessão em `data/brutos/<ano>/<sessão>/`, com a data da coleta em `coleta.json`. A Fase 1 reaproveita essa cópia.

Saídas em `data/relatorios/`:

- `fase0_viabilidade.csv`: uma linha por sessão, com contagens, tamanhos e situação.
- `fase0_resumo.md`: resumo por ano.

O ano de 2020 deve aparecer como `sem_gp`, porque não houve GP em Interlagos.

### Situação de cada sessão

| Situação | Significado |
| --- | --- |
| `ok` | Voltas, telemetria e posição x/y carregadas |
| `parcial: sem telemetria` | Vieram voltas, mas não a telemetria do carro |
| `parcial: sem posição x/y` | Veio a telemetria, mas não a posição na pista |
| `vazio` | Nenhuma volta. O FastF1 não lança erro quando a API falha, só avisa no log |
| `sem_gp` | Não houve GP em Interlagos naquele ano |
| `erro: ...` | Falha ao carregar, com a mensagem original |

### Conta F1

Desde outubro de 2026 a F1 exige login nas suas APIs de dados, e o FastF1 (3.9 em diante) pede e-mail e senha de uma conta com F1TV Access ou plano superior.

- **Sem `--login` (padrão):** o programa não pede senha e segue sem conta. Sessões que dependem de login aparecem como `vazio` ou `parcial`. Esse é o teste que mostra o que ainda é público.
- **Com `--login`:** o FastF1 pede e-mail e senha uma vez e guarda só um token, válido por alguns dias. Também dá para usar as variáveis `F1_USERNAME` e `F1_PASSWORD`, guardadas apenas no arquivo `.env`, que fica fora do Git.

```bash
python -m interlagos_pitwall.fase0 --de 2018 --ate 2026 --login
```

## Como extrair o relatório de PU da FIA

1. No site da FIA, abra os documentos do GP de São Paulo e baixe o PDF "PU Elements used per Driver up to now".
2. Rode o extrator:

   ```bash
   python -m interlagos_pitwall.fia_pu caminho/do/relatorio.pdf --ano 2025
   ```

3. O resultado vai para `data/processados/pu_elementos_<ano>.csv`. Confira o número de pilotos e uma linha contra o PDF.

O extrator tenta, nesta ordem: a tabela com cabeçalho, a tabela sem cabeçalho com as siglas lidas do texto, e o texto corrido. As siglas dos dois regulamentos viram as mesmas siglas do projeto (por exemplo, EXH vira EX e PU-CE vira CE).

## Nota de decisão

Preencher depois de rodar a carga e o extrator.

| Pergunta | Resultado | Decisão |
| --- | --- | --- |
| Edições com situação `ok` em todas as sessões | | |
| Tamanho médio por edição (MB) | | |
| Tempo de carga por edição, sem cache | | |
| Extração do relatório de PU | | |
| Banco: SQLite ou PostgreSQL | | |
| Onde o daemon vai rodar | | |

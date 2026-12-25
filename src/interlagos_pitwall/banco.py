"""Banco DuckDB do projeto: esquema e gravação idempotente.

As tabelas ficam em data/pitwall.duckdb. A telemetria fica fora do banco, em
arquivos Parquet por sessão, e é lida pelas visões telemetria_carro e
telemetria_posicao.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from interlagos_pitwall import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS circuito (
    circuito_id VARCHAR PRIMARY KEY,
    nome VARCHAR,
    extensao_m INTEGER
);

CREATE TABLE IF NOT EXISTS evento (
    evento_id VARCHAR PRIMARY KEY,
    ano INTEGER NOT NULL,
    rodada INTEGER,
    nome VARCHAR,
    circuito_id VARCHAR,
    data DATE,
    era VARCHAR,
    fonte VARCHAR
);

CREATE TABLE IF NOT EXISTS sessao (
    sessao_id VARCHAR PRIMARY KEY,
    evento_id VARCHAR NOT NULL,
    nome VARCHAR,
    inicio TIMESTAMP,
    condicao VARCHAR,
    chuva_pct DOUBLE,
    temp_ar_media DOUBLE,
    temp_pista_media DOUBLE
);

CREATE TABLE IF NOT EXISTS participacao (
    evento_id VARCHAR,
    piloto_numero VARCHAR,
    piloto_codigo VARCHAR,
    piloto_nome VARCHAR,
    equipe VARCHAR,
    PRIMARY KEY (evento_id, piloto_numero)
);

CREATE TABLE IF NOT EXISTS resultado (
    sessao_id VARCHAR,
    piloto_numero VARCHAR,
    piloto_codigo VARCHAR,
    posicao INTEGER,
    posicao_classificada VARCHAR,
    grid INTEGER,
    voltas INTEGER,
    status VARCHAR,
    pontos DOUBLE,
    fonte VARCHAR,
    PRIMARY KEY (sessao_id, piloto_numero)
);

CREATE TABLE IF NOT EXISTS volta (
    sessao_id VARCHAR,
    piloto_numero VARCHAR,
    piloto_codigo VARCHAR,
    numero INTEGER,
    tempo_s DOUBLE,
    setor1_s DOUBLE,
    setor2_s DOUBLE,
    setor3_s DOUBLE,
    composto VARCHAR,
    idade_pneu DOUBLE,
    pneu_novo BOOLEAN,
    stint INTEGER,
    inicio_s DOUBLE,
    fim_s DOUBLE,
    saida_box BOOLEAN,
    entrada_box BOOLEAN,
    status_pista VARCHAR,
    posicao INTEGER,
    apagada BOOLEAN,
    precisa BOOLEAN,
    vel_i1 DOUBLE,
    vel_i2 DOUBLE,
    vel_fl DOUBLE,
    vel_st DOUBLE,
    fonte VARCHAR,
    PRIMARY KEY (sessao_id, piloto_numero, numero)
);

CREATE TABLE IF NOT EXISTS clima (
    sessao_id VARCHAR,
    instante_s DOUBLE,
    temp_ar DOUBLE,
    umidade DOUBLE,
    pressao DOUBLE,
    chuva BOOLEAN,
    temp_pista DOUBLE,
    vento_direcao DOUBLE,
    vento_velocidade DOUBLE
);

CREATE TABLE IF NOT EXISTS minissetor (
    circuito_id VARCHAR,
    ano INTEGER,
    indice INTEGER,
    dist_inicio_m DOUBLE,
    dist_fim_m DOUBLE,
    PRIMARY KEY (circuito_id, ano, indice)
);

CREATE TABLE IF NOT EXISTS tempo_minissetor (
    sessao_id VARCHAR,
    piloto_numero VARCHAR,
    volta INTEGER,
    indice INTEGER,
    tempo_s DOUBLE,
    incerteza_s DOUBLE,
    PRIMARY KEY (sessao_id, piloto_numero, volta, indice)
);

CREATE TABLE IF NOT EXISTS limite_elemento (
    sigla VARCHAR,
    ano INTEGER,
    limite INTEGER,
    fonte VARCHAR,
    PRIMARY KEY (sigla, ano)
);

CREATE TABLE IF NOT EXISTS uso_elemento (
    evento_id VARCHAR,
    piloto_numero VARCHAR,
    sigla VARCHAR,
    contagem_acumulada INTEGER,
    novo_no_evento INTEGER,
    PRIMARY KEY (evento_id, piloto_numero, sigla)
);

CREATE TABLE IF NOT EXISTS penalidade (
    evento_id VARCHAR,
    piloto_numero VARCHAR,
    posicoes_grid INTEGER,
    motivo VARCHAR
);

CREATE TABLE IF NOT EXISTS ingestao (
    sessao_id VARCHAR,
    fonte VARCHAR,
    estado VARCHAR,
    voltas INTEGER,
    amostras_carro BIGINT,
    checksum VARCHAR,
    coletado_em TIMESTAMP,
    mensagem VARCHAR,
    PRIMARY KEY (sessao_id, fonte)
);
"""

TABELAS = (
    "circuito",
    "evento",
    "sessao",
    "participacao",
    "resultado",
    "volta",
    "clima",
    "minissetor",
    "tempo_minissetor",
    "limite_elemento",
    "uso_elemento",
    "penalidade",
    "ingestao",
)


def conectar(caminho: str | Path | None = None) -> duckdb.DuckDBPyConnection:
    """Abre (ou cria) o banco e garante que todas as tabelas existem."""
    destino = Path(caminho) if caminho is not None else config.caminho_banco()
    destino.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(destino))
    con.execute(ESQUEMA)
    con.execute(
        "INSERT OR REPLACE INTO circuito VALUES (?, ?, ?)",
        [config.CIRCUITO_ID, config.NOME_CIRCUITO, config.EXTENSAO_PISTA_M],
    )
    return con


def substituir(con: duckdb.DuckDBPyConnection, tabela: str, filtro: dict, dados: pd.DataFrame | None) -> int:
    """Apaga as linhas que casam com o filtro e grava as novas.

    Rodar duas vezes com os mesmos dados deixa o banco igual: é isso que
    permite repetir a carga (e o daemon) sem duplicar nada.
    """
    if tabela not in TABELAS:
        raise ValueError(f"Tabela desconhecida: {tabela}")
    condicao = " AND ".join(f"{coluna} = ?" for coluna in filtro)
    con.execute(f"DELETE FROM {tabela} WHERE {condicao}", list(filtro.values()))
    if dados is None or dados.empty:
        return 0
    con.register("_novos_dados", dados)
    try:
        con.execute(f"INSERT INTO {tabela} BY NAME SELECT * FROM _novos_dados")
    finally:
        con.unregister("_novos_dados")
    return len(dados)


def ja_carregada(con: duckdb.DuckDBPyConnection, sessao_id: str, fonte: str) -> bool:
    """True se a sessão já foi carregada com sucesso daquela fonte."""
    linha = con.execute(
        "SELECT estado FROM ingestao WHERE sessao_id = ? AND fonte = ?", [sessao_id, fonte]
    ).fetchone()
    return bool(linha) and linha[0] == "ok"


def criar_visoes_telemetria(con: duckdb.DuckDBPyConnection, pasta: Path) -> list[str]:
    """Cria as visões sobre os arquivos Parquet de telemetria que existirem."""
    criadas = []
    for nome, arquivo in (("telemetria_carro", "carro.parquet"), ("telemetria_posicao", "posicao.parquet")):
        if not any(pasta.glob(f"*/*/{arquivo}")):
            continue
        padrao = (pasta / "*" / "*" / arquivo).as_posix()
        con.execute(
            f"CREATE OR REPLACE VIEW {nome} AS "
            f"SELECT * FROM read_parquet('{padrao}', union_by_name = true)"
        )
        criadas.append(nome)
    return criadas


def contagens(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Número de linhas de cada tabela."""
    return {tabela: con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0] for tabela in TABELAS}

"""Configurações centrais: caminhos, eras de regulamento e siglas de elementos.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# Raiz do repositório (src/interlagos_pitwall/config.py -> sobe duas pastas)
RAIZ = Path(__file__).resolve().parents[2]

# Interlagos no calendário do FastF1 e na Jolpica
CIRCUITO_ID = "interlagos"
NOME_CIRCUITO = "Autódromo José Carlos Pace (Interlagos)"
PAIS_INTERLAGOS = "Brazil"
LOCAIS_INTERLAGOS = ("são paulo", "sao paulo", "interlagos")
EXTENSAO_PISTA_M = 4309

# Primeira temporada com telemetria pública (FastF1)
PRIMEIRA_TEMPORADA_TELEMETRIA = 2018

# Eras de regulamento usadas nas comparações entre temporadas
ERAS = (
    (2018, 2021, "2018–2021"),
    (2022, 2025, "2022–2025"),
    (2026, 9999, "2026 em diante"),
)

# Siglas canônicas dos elementos da unidade de potência (todos os anos)
SIGLAS_ELEMENTOS = ("ICE", "TC", "MGU-H", "MGU-K", "ES", "CE", "EX", "PU-ANC")


def era_do_ano(ano: int) -> str:
    """Devolve o nome da era de regulamento de uma temporada."""
    for inicio, fim, nome in ERAS:
        if inicio <= ano <= fim:
            return nome
    raise ValueError(f"Temporada fora das eras previstas: {ano}")


ARQUIVO_BANCO = "pitwall.duckdb"


def slug(texto: str) -> str:
    """'Practice 1' -> 'practice_1' (nome seguro para pastas e identificadores)."""
    return re.sub(r"[^a-z0-9]+", "_", str(texto).lower()).strip("_")


def pasta_dados() -> Path:
    """Pasta base dos dados; pode ser trocada pela variável INTERLAGOS_DADOS."""
    return Path(os.environ.get("INTERLAGOS_DADOS") or RAIZ / "data")


def pastas() -> dict[str, Path]:
    """Subpastas usadas pelo projeto, a partir da pasta base de dados."""
    base = pasta_dados()
    return {
        "cache": base / "cache_fastf1",
        "brutos": base / "brutos",
        "processados": base / "processados",
        "relatorios": base / "relatorios",
        "telemetria": base / "telemetria",
    }


def caminho_banco() -> Path:
    """Arquivo do banco DuckDB, dentro da pasta de dados."""
    return pasta_dados() / ARQUIVO_BANCO


def garantir_pastas() -> dict[str, Path]:
    """Cria as subpastas de dados, se ainda não existirem, e as devolve."""
    caminhos = pastas()
    for caminho in caminhos.values():
        caminho.mkdir(parents=True, exist_ok=True)
    return caminhos

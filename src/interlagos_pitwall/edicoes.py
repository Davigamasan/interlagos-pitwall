"""Localiza as edições do GP de F1 em Interlagos no calendário do FastF1.

A edição é encontrada pelo calendário de cada ano (país Brazil), sem lista
fixa, para que as temporadas de 2027 em diante funcionem sem mudar o código.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from interlagos_pitwall import config


def filtrar_interlagos(calendario: pd.DataFrame) -> pd.DataFrame:
    """Devolve as linhas do calendário que correspondem ao GP em Interlagos."""
    if calendario.empty:
        return calendario
    pais = calendario["Country"].astype(str).str.strip().str.lower()
    local = calendario["Location"].astype(str).str.strip().str.lower()
    no_brasil = pais == config.PAIS_INTERLAGOS.lower()
    em_sao_paulo = local.apply(lambda texto: any(nome in texto for nome in config.LOCAIS_INTERLAGOS))
    return calendario[no_brasil | em_sao_paulo]


def sessoes_do_evento(evento: pd.Series) -> list[str]:
    """Nomes das sessões do fim de semana (treinos, sprint, classificação, corrida)."""
    nomes = []
    for numero in range(1, 6):
        nome = evento.get(f"Session{numero}")
        if isinstance(nome, str) and nome.strip() and nome.strip().lower() != "none":
            nomes.append(nome.strip())
    return nomes


def anos_com_telemetria(ate: int | None = None) -> list[int]:
    """Temporadas de 2018 até o ano informado (ou o ano atual)."""
    ultimo = ate if ate is not None else dt.date.today().year
    return list(range(config.PRIMEIRA_TEMPORADA_TELEMETRIA, ultimo + 1))


def evento_interlagos(ano: int):
    """Evento do FastF1 do GP em Interlagos no ano, ou None se não houve GP.

    Exige acesso à internet (calendário da F1) ou ao cache local do FastF1.
    """
    import fastf1

    calendario = fastf1.get_event_schedule(ano, include_testing=False)
    linhas = filtrar_interlagos(calendario)
    if linhas.empty:
        return None
    rodada = int(linhas.iloc[0]["RoundNumber"])
    return calendario.get_event_by_round(rodada)

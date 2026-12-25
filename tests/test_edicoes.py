"""Testes da localização das edições de Interlagos (sem acesso à rede)."""

import pandas as pd

from interlagos_pitwall import edicoes


def calendario(*eventos):
    return pd.DataFrame(
        [
            {"RoundNumber": rodada, "Country": pais, "Location": local, "EventName": nome}
            for rodada, pais, local, nome in eventos
        ]
    )


def test_encontra_gp_do_brasil_pelo_pais():
    cal = calendario(
        (19, "Mexico", "Mexico City", "Mexico City Grand Prix"),
        (20, "Brazil", "São Paulo", "São Paulo Grand Prix"),
        (21, "United States", "Las Vegas", "Las Vegas Grand Prix"),
    )
    resultado = edicoes.filtrar_interlagos(cal)
    assert list(resultado["RoundNumber"]) == [20]


def test_encontra_pelo_local_mesmo_com_pais_diferente():
    cal = calendario((20, "Brasil", "Sao Paulo", "Brazilian Grand Prix"))
    assert len(edicoes.filtrar_interlagos(cal)) == 1


def test_ano_sem_gp_em_interlagos():
    cal = calendario(
        (1, "Austria", "Spielberg", "Austrian Grand Prix"),
        (2, "Austria", "Spielberg", "Styrian Grand Prix"),
    )
    assert edicoes.filtrar_interlagos(cal).empty


def test_sessoes_do_evento_ignora_vazias():
    evento = pd.Series(
        {
            "Session1": "Practice 1",
            "Session2": "Sprint Qualifying",
            "Session3": "Sprint",
            "Session4": "Qualifying",
            "Session5": "Race",
        }
    )
    assert edicoes.sessoes_do_evento(evento) == [
        "Practice 1",
        "Sprint Qualifying",
        "Sprint",
        "Qualifying",
        "Race",
    ]
    incompleto = pd.Series({"Session1": "Practice 1", "Session2": "None", "Session3": float("nan")})
    assert edicoes.sessoes_do_evento(incompleto) == ["Practice 1"]


def test_anos_com_telemetria_comecam_em_2018():
    assert edicoes.anos_com_telemetria(2021) == [2018, 2019, 2020, 2021]

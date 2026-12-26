"""Testes da Fase 1 com dados simulados (sem rede, sem FastF1 real).

Pilotos, equipes e tempos são fictícios.
"""

import pandas as pd
import pytest

from interlagos_pitwall import banco, carga_fastf1, historico, openf1, validacao


# ---------------------------------------------------------------- simulações


def _telemetria(numeros, colunas):
    tabelas = {}
    for numero in numeros:
        tabelas[numero] = pd.DataFrame(
            {
                "SessionTime": pd.to_timedelta(range(10), unit="s"),
                "Date": pd.date_range("2024-11-03 15:00", periods=10, freq="s"),
                **{coluna: range(10) for coluna in colunas},
            }
        )
    return tabelas


class SessaoSimulada:
    """Imita fastf1.core.Session depois de load()."""

    def __init__(self, com_voltas=True, chuva=(False, False, False, False)):
        self.date = pd.Timestamp("2024-11-03 15:00")
        self.results = pd.DataFrame(
            {
                "DriverNumber": ["1", "44"],
                "Abbreviation": ["AAA", "BBB"],
                "FullName": ["Piloto Alfa", "Piloto Beta"],
                "TeamName": ["Equipe Um", "Equipe Dois"],
                "Position": [1.0, 2.0],
                "ClassifiedPosition": ["1", "2"],
                "GridPosition": [2.0, 1.0],
                "Laps": [2.0, 2.0],
                "Status": ["Finished", "Finished"],
                "Points": [25.0, 18.0],
            }
        )
        voltas = pd.DataFrame(
            {
                "DriverNumber": ["1", "1", "44", "44"],
                "Driver": ["AAA", "AAA", "BBB", "BBB"],
                "LapNumber": [1.0, 2.0, 1.0, 2.0],
                "LapTime": pd.to_timedelta([75.1, 72.3, 75.6, 72.9], unit="s"),
                "Sector1Time": pd.to_timedelta([18.0, 17.5, 18.2, 17.6], unit="s"),
                "Compound": ["MEDIUM", "MEDIUM", "SOFT", "SOFT"],
                "TyreLife": [1.0, 2.0, 1.0, 2.0],
                "FreshTyre": [True, True, False, False],
                "Stint": [1.0, 1.0, 1.0, 1.0],
                "LapStartTime": pd.to_timedelta([0, 75.1, 0, 75.6], unit="s"),
                "Time": pd.to_timedelta([75.1, 147.4, 75.6, 148.5], unit="s"),
                "PitOutTime": pd.to_timedelta([None, None, None, None]),
                "PitInTime": pd.to_timedelta([None, None, None, 140.0], unit="s"),
                "TrackStatus": ["1", "1", "1", "1"],
                "Position": [1.0, 1.0, 2.0, 2.0],
                "Deleted": [False, False, False, False],
                "IsAccurate": [True, True, True, True],
                "SpeedST": [310.0, 315.0, 309.0, 312.0],
            }
        )
        self.laps = voltas if com_voltas else pd.DataFrame()
        self.weather_data = pd.DataFrame(
            {
                "Time": pd.to_timedelta(range(4), unit="min"),
                "AirTemp": [24.0, 24.2, 24.4, 24.6],
                "TrackTemp": [40.0, 41.0, 42.0, 43.0],
                "Rainfall": list(chuva),
            }
        )
        # 241 imita um carro de segurança: tem telemetria, mas não está no resultado
        self.car_data = _telemetria(["1", "44", "241"], ["Speed", "RPM", "nGear", "Throttle", "Brake"])
        self.pos_data = _telemetria(["1", "44", "241"], ["X", "Y", "Z"])

    def load(self, **_):
        return None


class EventoSimulado(pd.Series):
    sessoes: dict = {}

    def get_session(self, nome):
        return self.sessoes[nome]


@pytest.fixture
def con(tmp_path):
    conexao = banco.conectar(tmp_path / "teste.duckdb")
    yield conexao
    conexao.close()


def contar(con, tabela, sid):
    return con.execute(f"SELECT COUNT(*) FROM {tabela} WHERE sessao_id = ?", [sid]).fetchone()[0]


# ---------------------------------------------------------------- banco


def test_esquema_cria_todas_as_tabelas(con):
    tabelas = set(con.execute("SELECT table_name FROM information_schema.tables").df()["table_name"])
    assert set(banco.TABELAS) <= tabelas
    assert con.execute("SELECT nome FROM circuito").fetchone()[0].startswith("Autódromo José Carlos Pace")


def test_substituir_recusa_tabela_desconhecida(con):
    with pytest.raises(ValueError):
        banco.substituir(con, "tabela_que_nao_existe", {"a": 1}, pd.DataFrame())


# ---------------------------------------------------------------- FastF1


def test_grava_sessao_completa(con, tmp_path):
    registro = carga_fastf1.gravar_sessao(con, 2024, "Race", SessaoSimulada(), tmp_path / "telemetria")
    sid = "2024-interlagos-race"
    assert registro["estado"] == "ok"
    assert contar(con, "volta", sid) == 4
    assert contar(con, "resultado", sid) == 2
    assert contar(con, "clima", sid) == 4
    condicao = con.execute("SELECT condicao, chuva_pct FROM sessao WHERE sessao_id = ?", [sid]).fetchone()
    assert condicao == ("seca", 0.0)

    entrada = con.execute(
        "SELECT entrada_box FROM volta WHERE sessao_id = ? AND piloto_numero = '44' AND numero = 2", [sid]
    ).fetchone()[0]
    assert entrada is True

    banco.criar_visoes_telemetria(con, tmp_path / "telemetria")
    pilotos = set(con.execute("SELECT DISTINCT piloto_numero FROM telemetria_carro").df()["piloto_numero"])
    assert pilotos == {"1", "44"}  # o 241 ficou de fora
    assert con.execute("SELECT COUNT(*) FROM telemetria_posicao").fetchone()[0] == 20


def test_recarregar_nao_duplica(con, tmp_path):
    for _ in range(2):
        carga_fastf1.gravar_sessao(con, 2024, "Race", SessaoSimulada(), tmp_path / "telemetria")
    assert contar(con, "volta", "2024-interlagos-race") == 4
    assert contar(con, "ingestao", "2024-interlagos-race") == 1
    assert con.execute("SELECT COUNT(*) FROM participacao").fetchone()[0] == 2


@pytest.mark.parametrize(
    ("chuva", "condicao"),
    [((False,) * 4, "seca"), ((True, False, False, False), "mista"), ((True, True, True, False), "molhada")],
)
def test_condicao_da_pista(chuva, condicao):
    assert carga_fastf1.resumo_clima(SessaoSimulada(chuva=chuva).weather_data)["condicao"] == condicao


def test_carregar_ano_pula_sessoes_ja_carregadas(con, tmp_path, monkeypatch, capsys):
    evento = EventoSimulado({"EventName": "São Paulo Grand Prix", "RoundNumber": 21, "EventDate": "2024-11-03",
                             "Session1": "Race"})
    EventoSimulado.sessoes = {"Race": SessaoSimulada()}
    monkeypatch.setattr(carga_fastf1.edicoes, "evento_interlagos", lambda ano: evento)
    assert len(carga_fastf1.carregar_ano(con, 2024, tmp_path)) == 1
    assert carga_fastf1.carregar_ano(con, 2024, tmp_path) == []
    assert "já carregada" in capsys.readouterr().out
    assert con.execute("SELECT era FROM evento").fetchone()[0] == "2022–2025"


# ---------------------------------------------------------------- OpenF1

VOLTAS_OPENF1 = [
    {"driver_number": 1, "lap_number": 1, "lap_duration": 80.5, "duration_sector_1": 20.1,
     "i1_speed": 290, "st_speed": 312, "is_pit_out_lap": False},
    {"driver_number": 1, "lap_number": 2, "lap_duration": 73.2, "duration_sector_1": 18.0,
     "i1_speed": 295, "st_speed": 318, "is_pit_out_lap": False},
    {"driver_number": 44, "lap_number": 1, "lap_duration": 81.0, "duration_sector_1": 20.4,
     "i1_speed": 288, "st_speed": 311, "is_pit_out_lap": False},
]
STINTS_OPENF1 = [
    {"driver_number": 1, "stint_number": 1, "lap_start": 1, "lap_end": 24, "compound": "MEDIUM", "tyre_age_at_start": 3},
    {"driver_number": 44, "stint_number": 1, "lap_start": 1, "lap_end": 24, "compound": "SOFT", "tyre_age_at_start": 0},
]


def test_tabela_voltas_openf1():
    tabela = openf1.tabela_voltas(VOLTAS_OPENF1, STINTS_OPENF1, "2023-interlagos-sprint", {"1": "AAA", "44": "BBB"})
    assert len(tabela) == 3
    volta2 = tabela[(tabela["piloto_numero"] == "1") & (tabela["numero"] == 2)].iloc[0]
    assert volta2["composto"] == "MEDIUM"
    assert volta2["idade_pneu"] == 4  # 3 voltas de uso antes do stint + 1
    assert volta2["piloto_codigo"] == "AAA"


def test_openf1_completa_sprint_sem_voltas(con, tmp_path):
    sid = "2023-interlagos-sprint"
    evento = pd.Series({"EventName": "São Paulo Grand Prix", "RoundNumber": 20, "EventDate": "2023-11-05"})
    carga_fastf1.gravar_evento(con, 2023, evento)
    registro = carga_fastf1.gravar_sessao(con, 2023, "Sprint", SessaoSimulada(com_voltas=False), tmp_path)
    assert registro["estado"] == "parcial: sem voltas"

    def buscar_falso(recurso, **_):
        return {"sessions": [{"session_key": 9999}], "laps": VOLTAS_OPENF1, "stints": STINTS_OPENF1}[recurso]

    resumo = openf1.completar(con, buscar_fn=buscar_falso)
    assert resumo[0]["estado"] == "ok"
    assert contar(con, "volta", sid) == 3

    # recarregar o FastF1 (ainda sem voltas) não apaga as voltas do OpenF1
    carga_fastf1.gravar_sessao(con, 2023, "Sprint", SessaoSimulada(com_voltas=False), tmp_path)
    assert contar(con, "volta", sid) == 3
    assert openf1.completar(con, buscar_fn=buscar_falso) == []


# ---------------------------------------------------------------- Jolpica


class RespostaJolpica:
    def __init__(self, paginas, indice=0):
        self.paginas, self.indice = paginas, indice
        self.description, self.content = paginas[indice]

    def get_next_result_page(self):
        if self.indice + 1 >= len(self.paginas):
            raise ValueError("No more data")
        return RespostaJolpica(self.paginas, self.indice + 1)


def _corrida(ano, rodada):
    return {"season": ano, "round": rodada, "raceName": "Brazilian Grand Prix", "raceDate": f"{ano}-04-01",
            "circuitId": "interlagos"}


def _resultados(pilotos):
    return pd.DataFrame(
        [
            {"number": n, "position": p, "positionText": str(p), "points": 10.0 - p, "grid": p, "laps": 2,
             "status": "Finished", "driverId": d, "driverCode": None, "givenName": "Nome", "familyName": d.title(),
             "constructorName": "Equipe"}
            for n, p, d in pilotos
        ]
    )


class ErgastSimulado:
    def __init__(self, falhar_voltas=False):
        self.falhar_voltas = falhar_voltas

    def get_race_results(self, **_):
        pagina1 = (pd.DataFrame([_corrida(1975, 2), _corrida(1999, 2)]),
                   [_resultados([(1, 1, "fulano")]), _resultados([(3, 1, "ciclano")])])
        # a corrida de 1999 continua na segunda página; 2019 é da época do FastF1
        pagina2 = (pd.DataFrame([_corrida(1999, 2), _corrida(2019, 20)]),
                   [_resultados([(7, 2, "beltrano")]), _resultados([(44, 1, "outro")])])
        return RespostaJolpica([pagina1, pagina2])

    def get_lap_times(self, season, round, limit):
        if self.falhar_voltas:
            from fastf1.exceptions import RateLimitExceededError

            raise RateLimitExceededError("200 calls/h")
        tempos = pd.DataFrame(
            {"number": [1, 1, 2, 2], "driverId": ["ciclano", "beltrano", "ciclano", "beltrano"],
             "position": [1, 2, 1, 2], "time": pd.to_timedelta([80.0, 80.5, 79.0, 79.8], unit="s")}
        )
        return RespostaJolpica([(pd.DataFrame([_corrida(season, round)]), [tempos])])


def test_historico_resultados_e_voltas(con):
    resumo = historico.carregar_historico(con, ErgastSimulado(), com_voltas=True)
    assert [linha["ano"] for linha in resumo] == [1975, 1999]
    assert contar(con, "resultado", "1999-interlagos-race") == 2  # juntou as duas páginas
    assert contar(con, "volta", "1999-interlagos-race") == 4
    assert contar(con, "volta", "1975-interlagos-race") == 0  # antes de 1996 não há voltas
    assert con.execute("SELECT COUNT(*) FROM evento WHERE ano = 2019").fetchone()[0] == 0
    validado = validacao.validar_voltas(con)
    assert validado["bate"].all()


def test_historico_para_no_limite_da_jolpica(con):
    resumo = historico.carregar_historico(con, ErgastSimulado(falhar_voltas=True), com_voltas=True)
    assert resumo[-1] == {"ano": 1999, "estado": "pendente", "pilotos": 2, "voltas": 0}
    # na próxima execução, só a corrida pendente é refeita
    resumo = historico.carregar_historico(con, ErgastSimulado(), com_voltas=True)
    assert [linha["ano"] for linha in resumo] == [1999]


# ---------------------------------------------------------------- validação


def test_validacao_aponta_diferenca(con, tmp_path):
    carga_fastf1.gravar_sessao(con, 2024, "Race", SessaoSimulada(), tmp_path)
    con.execute("UPDATE resultado SET voltas = 3 WHERE piloto_numero = '44'")
    tabela = validacao.validar_voltas(con)
    assert tabela.set_index("piloto_numero").loc["44", "diferenca"] == -1
    resumo = validacao.gerar_resumo(con, tabela)
    assert "1 de 2 pilotos (50.0%)" in resumo
    assert "| volta | 4 |" in resumo

"""Testes da medição de sessões com uma sessão simulada (sem FastF1 e sem rede)."""

import pandas as pd

from interlagos_pitwall import fase0, volume


class SessaoSimulada:
    """Imita os atributos de fastf1.core.Session usados na Fase 0."""

    def __init__(self, com_telemetria=True):
        self.laps = pd.DataFrame(
            {
                "Driver": ["AAA", "AAA", "BBB", "BBB"],
                "LapNumber": [1, 2, 1, 2],
                "LapTime": pd.to_timedelta([72.1, 71.8, 72.5, None], unit="s"),
                "Compound": ["SOFT", "SOFT", "MEDIUM", None],
                "TyreLife": [1.0, 2.0, 1.0, 2.0],
            }
        )
        self.weather_data = pd.DataFrame({"AirTemp": [24.0, 24.5], "Rainfall": [False, False]})
        self._com_telemetria = com_telemetria

    def _telemetria(self, colunas):
        return {
            "1": pd.DataFrame({c: range(50) for c in colunas}),
            "2": pd.DataFrame({c: range(30) for c in colunas}),
        }

    @property
    def car_data(self):
        if not self._com_telemetria:
            raise RuntimeError("telemetria não carregada")
        return self._telemetria(["Speed", "RPM", "nGear", "Throttle", "Brake"])

    @property
    def pos_data(self):
        if not self._com_telemetria:
            raise RuntimeError("telemetria não carregada")
        return self._telemetria(["X", "Y", "Z"])


def test_tamanho_parquet():
    assert volume.tamanho_parquet(pd.DataFrame()) == 0
    assert volume.tamanho_parquet(None) == 0
    tabela = pd.DataFrame({"t": pd.to_timedelta([1, 2], unit="s"), "v": [300.0, 310.0]})
    assert volume.tamanho_parquet(tabela) > 0


def test_medir_sessao_completa():
    medidas = volume.medir_tabelas(volume.tabelas_da_sessao(SessaoSimulada()))
    assert medidas["pilotos"] == 2
    assert medidas["voltas"] == 4
    assert medidas["voltas_com_composto_pct"] == 75.0
    assert medidas["amostras_carro"] == 80
    assert medidas["amostras_posicao"] == 80
    assert medidas["tem_posicao_xy"] is True
    assert medidas["linhas_clima"] == 2
    partes = ["bytes_voltas", "bytes_carro", "bytes_posicao", "bytes_clima"]
    assert medidas["bytes_total"] == sum(medidas[p] for p in partes) > 0


def test_medir_sessao_sem_telemetria():
    medidas = volume.medir_tabelas(volume.tabelas_da_sessao(SessaoSimulada(com_telemetria=False)))
    assert medidas["voltas"] == 4
    assert medidas["amostras_carro"] == 0
    assert medidas["tem_posicao_xy"] is False


def test_resumo_por_ano():
    linhas = [
        {"ano": 2019, "evento": "Brazilian Grand Prix", "sessao": "Race", "status": "ok",
         **volume.medir_tabelas(volume.tabelas_da_sessao(SessaoSimulada()))},
        {"ano": 2020, "evento": "", "sessao": "", "status": "sem_gp"},
        {"ano": 2021, "evento": "São Paulo Grand Prix", "sessao": "Race", "status": "erro: Timeout: x"},
    ]
    resumo = volume.gerar_resumo(fase0.montar_relatorio(linhas))
    assert "| 2019 | 1 | 0 | 4 | sim |" in resumo
    assert "| 2020 | sem GP em Interlagos |" in resumo
    assert "| 2021 | 0 | 1 | 0 | não |" in resumo
    assert "Média por edição" in resumo


def test_resumo_vazio():
    assert "Nenhuma sessão medida" in volume.gerar_resumo(pd.DataFrame())


def test_salvar_brutos(tmp_path):
    tabelas = volume.tabelas_da_sessao(SessaoSimulada())
    destino = tmp_path / "2019" / fase0.nome_de_pasta("Practice 1")
    fase0.salvar_brutos(tabelas, destino, {"ano": 2019, "sessao": "Practice 1"})
    assert destino.name == "practice_1"
    assert {p.name for p in destino.iterdir()} == {
        "voltas.parquet",
        "carro.parquet",
        "posicao.parquet",
        "clima.parquet",
        "coleta.json",
    }
    assert len(pd.read_parquet(destino / "voltas.parquet")) == 4


class EventoSimulado(pd.Series):
    """Imita fastf1.events.Event: sessões por nome e get_session()."""

    def get_session(self, nome):
        sessao = SessaoSimulada()
        sessao.load = lambda **_: None
        if nome == "Sprint":
            raise ConnectionError("API fora do ar")
        return sessao


def test_medir_ano_com_evento_simulado(monkeypatch, tmp_path):
    evento = EventoSimulado(
        {"EventName": "São Paulo Grand Prix", "Session1": "Practice 1", "Session2": "Sprint", "Session3": "Race"}
    )
    monkeypatch.setattr(fase0.edicoes, "evento_interlagos", lambda ano: evento)
    linhas = fase0.medir_ano(2024, None, tmp_path)
    assert [linha["sessao"] for linha in linhas] == ["Practice 1", "Sprint", "Race"]
    assert [linha["status"][:4] for linha in linhas] == ["ok", "erro", "ok"]
    assert (tmp_path / "2024" / "race" / "coleta.json").exists()


def test_medir_ano_sem_gp(monkeypatch):
    monkeypatch.setattr(fase0.edicoes, "evento_interlagos", lambda ano: None)
    assert fase0.medir_ano(2020, None, None) == [{"ano": 2020, "evento": "", "sessao": "", "status": "sem_gp"}]


def test_classificar_sessao():
    completa = volume.medir_tabelas(volume.tabelas_da_sessao(SessaoSimulada()))
    sem_telemetria = volume.medir_tabelas(volume.tabelas_da_sessao(SessaoSimulada(com_telemetria=False)))
    assert fase0.classificar(completa) == "ok"
    assert fase0.classificar(sem_telemetria) == "parcial: sem telemetria"
    assert fase0.classificar({"voltas": 0}) == "vazio"
    assert fase0.classificar({"voltas": 0, "amostras_carro": 338920}) == "parcial: sem voltas"


def test_sessao_vazia_nao_conta_como_ok(monkeypatch, tmp_path):
    """O FastF1 só avisa no log quando a API falha; a sessão volta vazia."""

    class SessaoVazia:
        laps = pd.DataFrame()
        weather_data = pd.DataFrame()
        car_data = {}
        pos_data = {}

        def load(self, **_):
            return None

    class EventoVazio(pd.Series):
        def get_session(self, nome):
            return SessaoVazia()

    evento = EventoVazio({"EventName": "São Paulo Grand Prix", "Session1": "Race"})
    monkeypatch.setattr(fase0.edicoes, "evento_interlagos", lambda ano: evento)
    linhas = fase0.medir_ano(2024, None, tmp_path)
    assert linhas[0]["status"] == "vazio"
    assert not (tmp_path / "2024").exists()


def test_sem_login_desliga_o_pedido_de_senha(monkeypatch):
    import io
    import sys

    monkeypatch.delenv("F1_USERNAME", raising=False)
    monkeypatch.delenv("F1_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "stdin", sys.stdin)
    assert fase0.preparar_login(False) is False
    assert isinstance(sys.stdin, io.StringIO)
    assert sys.stdin.isatty() is False


def test_login_com_credenciais_no_ambiente(monkeypatch):
    import sys

    monkeypatch.setenv("F1_USERNAME", "email@exemplo.com")
    monkeypatch.setenv("F1_PASSWORD", "segredo")
    entrada = sys.stdin
    assert fase0.preparar_login(False) is True
    assert sys.stdin is entrada


def test_resumo_informa_uso_da_conta():
    assert "Conta F1 (F1TV): não usada." in volume.gerar_resumo(pd.DataFrame(), com_login=False)

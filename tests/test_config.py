"""Testes da configuração central."""

import pytest

from interlagos_pitwall import config


@pytest.mark.parametrize(
    ("ano", "era"),
    [
        (2018, "2018–2021"),
        (2021, "2018–2021"),
        (2022, "2022–2025"),
        (2025, "2022–2025"),
        (2026, "2026 em diante"),
        (2030, "2026 em diante"),
    ],
)
def test_era_do_ano(ano, era):
    assert config.era_do_ano(ano) == era


def test_era_fora_do_intervalo():
    with pytest.raises(ValueError):
        config.era_do_ano(2017)


def test_garantir_pastas_usa_variavel_de_ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("INTERLAGOS_DADOS", str(tmp_path))
    caminhos = config.garantir_pastas()
    assert set(caminhos) == {"cache", "brutos", "processados", "relatorios", "telemetria"}
    for caminho in caminhos.values():
        assert caminho.is_dir()
        assert caminho.parent == tmp_path


def test_slug():
    assert config.slug("Practice 1") == "practice_1"
    assert config.slug("Sprint Qualifying") == "sprint_qualifying"


def test_caminho_banco(tmp_path, monkeypatch):
    monkeypatch.setenv("INTERLAGOS_DADOS", str(tmp_path))
    assert config.caminho_banco() == tmp_path / "pitwall.duckdb"

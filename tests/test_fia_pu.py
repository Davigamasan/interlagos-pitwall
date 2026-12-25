"""Testes do extrator do relatório de PU da FIA.

Os nomes de equipes e pilotos abaixo são fictícios; só o formato segue os
relatórios do delegado técnico da FIA.
"""

import pandas as pd

from interlagos_pitwall import fia_pu

TEXTO_RELATORIO_2025 = """\
2025 EXEMPLO GRAND PRIX
Technical Delegate's Report
The drivers entered in the 2025 Formula One Championship have used the below listed number
of power unit elements during this season so far:
ICE Internal Combustion Engine TC Turbo Charger
MGU-H Motor Generator Unit - Heat MGU-K Motor Generator Unit - Kinetic
ES Energy Store CE Control Electronics
EX Engine EXhaust system
N° Car Driver ICE TC MGU-H MGU-K ES CE EX
1 Equipe Alfa Motor Beta Fulano de Tal 4 4 4 4 2 2 3
22 Equipe Gama Motor Delta Ciclano Silva Souza 5 5 5 5 3 3 6
"""


def test_normaliza_siglas_dos_dois_regulamentos():
    assert fia_pu.normalizar_sigla("EXH") == "EX"
    assert fia_pu.normalizar_sigla("PU-CE") == "CE"
    assert fia_pu.normalizar_sigla("MGU-H") == "MGU-H"
    assert fia_pu.normalizar_sigla("pu-anc") == "PU-ANC"
    assert fia_pu.normalizar_sigla("Driver") is None


def test_tabela_com_cabecalho_2025():
    linhas = [
        ["N°", "Car", "Driver", "ICE", "TC", "MGU-H", "MGU-K", "ES", "CE", "EX"],
        ["1", "Equipe Alfa Motor Beta", "Fulano de Tal", "4", "4", "4", "4", "2", "2", "3"],
        ["", "", "", "", "", "", "", "", "", ""],
        ["22", "Equipe Gama\nMotor Delta", "Ciclano Souza", "5", "5", "5", "5", "3", "3", "6"],
    ]
    tabela = fia_pu.tabela_de_linhas(linhas)
    assert list(tabela.columns) == ["numero", "carro", "piloto", "ICE", "TC", "MGU-H", "MGU-K", "ES", "CE", "EX"]
    assert len(tabela) == 2
    assert tabela.loc[1, "carro"] == "Equipe Gama Motor Delta"
    assert tabela.loc[1, "EX"] == 6


def test_tabela_com_cabecalho_2026():
    linhas = [
        ["N°", "Car", "Driver", "ICE", "TC", "EXH", "MGU-K", "ES", "PU-CE", "PU-ANC"],
        ["7", "Equipe Alfa", "Beltrano Lima", "2", "2", "2", "1", "2", "2", "3"],
    ]
    tabela = fia_pu.tabela_de_linhas(linhas)
    assert "MGU-H" not in tabela.columns
    assert tabela.iloc[0][["ICE", "EX", "CE", "PU-ANC"]].tolist() == [2, 2, 2, 3]


def test_tabela_sem_cabecalho_usa_siglas_do_texto():
    siglas, linha_cabecalho = fia_pu.siglas_do_texto(TEXTO_RELATORIO_2025)
    assert siglas == ["ICE", "TC", "MGU-H", "MGU-K", "ES", "CE", "EX"]
    assert linha_cabecalho == 8
    linhas = [["1", "Equipe Alfa Motor Beta", "Fulano de Tal", "4", "4", "4", "4", "2", "2", "3"]]
    tabela = fia_pu.tabela_com_siglas(linhas, siglas)
    assert tabela.iloc[0]["piloto"] == "Fulano de Tal"
    assert tabela.iloc[0]["ES"] == 2


def test_plano_b_pelo_texto():
    tabela = fia_pu.extrair_de_texto(TEXTO_RELATORIO_2025)
    assert len(tabela) == 2
    assert tabela.loc[0, "carro_piloto"] == "Equipe Alfa Motor Beta Fulano de Tal"
    assert tabela.loc[1, "numero"] == 22
    assert tabela.loc[1, ["ICE", "EX"]].tolist() == [5, 6]


def test_texto_sem_tabela():
    assert fia_pu.extrair_de_texto("relatório sem a tabela de elementos").empty
    assert fia_pu.tabela_de_linhas([["a", "b"], ["1", "2"]]).empty
    assert isinstance(fia_pu.tabela_de_linhas([]), pd.DataFrame)

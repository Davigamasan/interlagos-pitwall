"""Completa pelo OpenF1 as sessões que o FastF1 trouxe sem voltas.

Na Fase 0, as Sprints de 2021, 2023 e 2024 vieram com telemetria e sem
voltas. O OpenF1 tem histórico gratuito de 2023 em diante, então completa as
de 2023 e 2024; a de 2021 continua sem voltas.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import datetime as dt
import time

import pandas as pd

from interlagos_pitwall import banco

FONTE = "OpenF1"
URL_BASE = "https://api.openf1.org/v1"
PRIMEIRO_ANO = 2023
PAUSA_S = 0.5  # o plano gratuito aceita poucas requisições por segundo


def buscar(recurso: str, **parametros) -> list[dict]:
    import requests

    resposta = requests.get(f"{URL_BASE}/{recurso}", params=parametros, timeout=30)
    resposta.raise_for_status()
    time.sleep(PAUSA_S)
    return resposta.json()


def chave_da_sessao(ano: int, nome_sessao: str, buscar_fn=buscar) -> int | None:
    sessoes = buscar_fn("sessions", year=ano, country_name="Brazil", session_name=nome_sessao)
    return int(sessoes[0]["session_key"]) if sessoes else None


def tabela_voltas(voltas: list[dict], stints: list[dict], sid: str, codigos: dict[str, str]) -> pd.DataFrame:
    """Converte voltas e stints do OpenF1 para a tabela volta do projeto."""
    if not voltas:
        return pd.DataFrame()
    tabela = pd.DataFrame(voltas)
    tabela["piloto_numero"] = tabela["driver_number"].astype(int).astype(str)

    composto, stint_num, idade = [], [], []
    por_piloto: dict[str, list[dict]] = {}
    for stint in stints:
        por_piloto.setdefault(str(int(stint["driver_number"])), []).append(stint)
    for numero, volta in zip(tabela["piloto_numero"], tabela["lap_number"]):
        achado = None
        for stint in por_piloto.get(numero, []):
            inicio = stint.get("lap_start") or 0
            fim = stint.get("lap_end") or 10_000
            if inicio <= volta <= fim:
                achado = stint
                break
        if achado is None:
            composto.append(None)
            stint_num.append(None)
            idade.append(None)
        else:
            composto.append(achado.get("compound"))
            stint_num.append(achado.get("stint_number"))
            idade.append((achado.get("tyre_age_at_start") or 0) + volta - (achado.get("lap_start") or volta))

    def coluna(nome):
        return tabela[nome] if nome in tabela.columns else pd.Series([None] * len(tabela))

    return pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": tabela["piloto_numero"],
            "piloto_codigo": tabela["piloto_numero"].map(codigos),
            "numero": pd.to_numeric(tabela["lap_number"], errors="coerce").astype("Int64"),
            "tempo_s": pd.to_numeric(coluna("lap_duration"), errors="coerce"),
            "setor1_s": pd.to_numeric(coluna("duration_sector_1"), errors="coerce"),
            "setor2_s": pd.to_numeric(coluna("duration_sector_2"), errors="coerce"),
            "setor3_s": pd.to_numeric(coluna("duration_sector_3"), errors="coerce"),
            "composto": pd.Series(composto, dtype="string"),
            "idade_pneu": pd.to_numeric(pd.Series(idade), errors="coerce"),
            "stint": pd.to_numeric(pd.Series(stint_num), errors="coerce").astype("Int64"),
            "saida_box": coluna("is_pit_out_lap").astype("boolean"),
            "vel_i1": pd.to_numeric(coluna("i1_speed"), errors="coerce"),
            "vel_i2": pd.to_numeric(coluna("i2_speed"), errors="coerce"),
            "vel_st": pd.to_numeric(coluna("st_speed"), errors="coerce"),
            "fonte": FONTE,
        }
    ).drop_duplicates(["piloto_numero", "numero"])


def sessoes_sem_voltas(con) -> pd.DataFrame:
    """Sessões do FastF1 com telemetria e sem voltas, nos anos cobertos pelo OpenF1."""
    return con.execute(
        """
        SELECT i.sessao_id, s.nome, e.ano, e.evento_id
        FROM ingestao i
        JOIN sessao s USING (sessao_id)
        JOIN evento e USING (evento_id)
        WHERE i.fonte = 'FastF1' AND i.estado = 'parcial: sem voltas' AND e.ano >= ?
        ORDER BY e.ano
        """,
        [PRIMEIRO_ANO],
    ).df()


def completar(con, buscar_fn=buscar) -> list[dict]:
    """Busca no OpenF1 as voltas das sessões que vieram sem voltas."""
    resumo = []
    for _, linha in sessoes_sem_voltas(con).iterrows():
        sid = linha["sessao_id"]
        if banco.ja_carregada(con, sid, FONTE):
            continue
        tabela = None
        try:
            chave = chave_da_sessao(int(linha["ano"]), linha["nome"], buscar_fn)
            if chave is None:
                raise LookupError("sessão não encontrada no OpenF1")
            voltas = buscar_fn("laps", session_key=chave)
            stints = buscar_fn("stints", session_key=chave)
            codigos = dict(
                con.execute(
                    "SELECT piloto_numero, piloto_codigo FROM participacao WHERE evento_id = ?",
                    [linha["evento_id"]],
                ).fetchall()
            )
            tabela = tabela_voltas(voltas, stints, sid, codigos)
            estado, mensagem = ("ok" if not tabela.empty else "vazio"), f"session_key {chave}"
        except Exception as erro:
            estado, mensagem = "erro", f"{type(erro).__name__}: {erro}"[:500]

        con.begin()
        quantidade = 0
        if tabela is not None:
            quantidade = banco.substituir(con, "volta", {"sessao_id": sid, "fonte": FONTE}, tabela)
        registro = {
            "sessao_id": sid,
            "fonte": FONTE,
            "estado": estado,
            "voltas": quantidade,
            "amostras_carro": 0,
            "checksum": None,
            "coletado_em": dt.datetime.now(),
            "mensagem": mensagem,
        }
        banco.substituir(con, "ingestao", {"sessao_id": sid, "fonte": FONTE}, pd.DataFrame([registro]))
        con.commit()
        resumo.append(registro)
        print(f"{int(linha['ano'])} | {linha['nome']:<20} | OpenF1: {estado} | {quantidade} voltas")
    return resumo

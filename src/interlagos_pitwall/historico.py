"""Edições de Interlagos antes da telemetria (até 2017), pela Jolpica.

Resultados de todas as corridas em Interlagos (1973–1977, 1979–1980 e de 1990
em diante) e, com a opção de voltas, os tempos de volta de 1996 a 2017.

O FastF1 limita a Jolpica a 200 chamadas por hora. Os resultados cabem em
cerca de 10 chamadas; as voltas pedem cerca de 15 por corrida. Se o limite
for atingido, a corrida fica como "pendente" e é retomada na próxima execução.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import datetime as dt

import pandas as pd

from interlagos_pitwall import banco, config

FONTE = "Jolpica"
PRIMEIRO_ANO_COM_VOLTAS = 1996
ULTIMO_ANO_HISTORICO = config.PRIMEIRA_TEMPORADA_TELEMETRIA - 1
LIMITE_POR_PAGINA = 100


def evento_id(ano: int) -> str:
    return f"{ano}-{config.CIRCUITO_ID}"


def sessao_id(ano: int) -> str:
    return f"{evento_id(ano)}-race"


def todas_as_paginas(resposta) -> tuple[pd.DataFrame, list[pd.DataFrame]]:
    """Junta as páginas de uma resposta da Jolpica (descrição e conteúdo)."""
    descricoes = [resposta.description]
    conteudos = list(resposta.content)
    while True:
        try:
            resposta = resposta.get_next_result_page()
        except ValueError:  # não há mais páginas
            break
        descricoes.append(resposta.description)
        conteudos.extend(resposta.content)
    return pd.concat(descricoes, ignore_index=True), conteudos


def resultados_por_corrida(descricao: pd.DataFrame, conteudos: list[pd.DataFrame]) -> dict[int, tuple[pd.Series, pd.DataFrame]]:
    """{ano: (dados da corrida, resultados)}, juntando corridas partidas entre páginas."""
    corridas: dict[int, tuple[pd.Series, list[pd.DataFrame]]] = {}
    for (_, linha), resultados in zip(descricao.iterrows(), conteudos):
        ano = int(linha["season"])
        if ano not in corridas:
            corridas[ano] = (linha, [])
        corridas[ano][1].append(resultados)
    return {
        ano: (linha, pd.concat(partes, ignore_index=True).drop_duplicates("number", keep="last"))
        for ano, (linha, partes) in corridas.items()
    }


def tabela_resultado(resultados: pd.DataFrame, sid: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": resultados["number"].astype("Int64").astype(str),
            "piloto_codigo": resultados.get("driverCode", resultados["driverId"]).fillna(resultados["driverId"]),
            "posicao": pd.to_numeric(resultados.get("position"), errors="coerce").astype("Int64"),
            "posicao_classificada": resultados.get("positionText").astype("string"),
            "grid": pd.to_numeric(resultados.get("grid"), errors="coerce").astype("Int64"),
            "voltas": pd.to_numeric(resultados.get("laps"), errors="coerce").astype("Int64"),
            "status": resultados.get("status").astype("string"),
            "pontos": pd.to_numeric(resultados.get("points"), errors="coerce"),
            "fonte": FONTE,
        }
    )


def tabela_participacao(resultados: pd.DataFrame, eid: str) -> pd.DataFrame:
    nome = (resultados.get("givenName").fillna("") + " " + resultados.get("familyName").fillna("")).str.strip()
    return pd.DataFrame(
        {
            "evento_id": eid,
            "piloto_numero": resultados["number"].astype("Int64").astype(str),
            "piloto_codigo": resultados.get("driverCode", resultados["driverId"]).fillna(resultados["driverId"]),
            "piloto_nome": nome,
            "equipe": resultados.get("constructorName"),
        }
    )


def tabela_voltas(tempos: pd.DataFrame, resultados: pd.DataFrame, sid: str) -> pd.DataFrame:
    """Converte os tempos de volta da Jolpica (por driverId) para a tabela volta."""
    if tempos.empty:
        return pd.DataFrame()
    numeros = dict(zip(resultados["driverId"], resultados["number"].astype("Int64").astype(str)))
    codigos = dict(zip(resultados["driverId"], resultados.get("driverCode", resultados["driverId"])))
    tabela = pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": tempos["driverId"].map(numeros),
            "piloto_codigo": tempos["driverId"].map(codigos),
            "numero": pd.to_numeric(tempos["number"], errors="coerce").astype("Int64"),
            "tempo_s": pd.to_timedelta(tempos["time"], errors="coerce").dt.total_seconds(),
            "posicao": pd.to_numeric(tempos.get("position"), errors="coerce").astype("Int64"),
            "fonte": FONTE,
        }
    )
    return tabela.dropna(subset=["piloto_numero", "numero"]).drop_duplicates(["piloto_numero", "numero"])


def _ingestao(sid: str, estado: str, voltas: int, mensagem: str | None = None) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "sessao_id": sid,
                "fonte": FONTE,
                "estado": estado,
                "voltas": voltas,
                "amostras_carro": 0,
                "checksum": None,
                "coletado_em": dt.datetime.now(),
                "mensagem": mensagem,
            }
        ]
    )


def carregar_historico(con, ergast, com_voltas: bool = False, refazer: bool = False) -> list[dict]:
    """Grava as edições de Interlagos até 2017. Devolve um resumo por ano."""
    from fastf1.exceptions import RateLimitExceededError

    resposta = ergast.get_race_results(circuit=config.CIRCUITO_ID, limit=LIMITE_POR_PAGINA)
    descricao, conteudos = todas_as_paginas(resposta)
    corridas = resultados_por_corrida(descricao, conteudos)

    resumo = []
    for ano in sorted(corridas):
        if ano > ULTIMO_ANO_HISTORICO:
            continue  # de 2018 em diante a fonte é o FastF1
        linha, resultados = corridas[ano]
        eid, sid = evento_id(ano), sessao_id(ano)
        quer_voltas = com_voltas and ano >= PRIMEIRO_ANO_COM_VOLTAS
        if not refazer and banco.ja_carregada(con, sid, FONTE):
            continue

        con.begin()
        try:
            data = pd.to_datetime(linha.get("raceDate"), errors="coerce")
            evento = pd.DataFrame(
                [
                    {
                        "evento_id": eid,
                        "ano": ano,
                        "rodada": int(linha["round"]),
                        "nome": linha.get("raceName"),
                        "circuito_id": config.CIRCUITO_ID,
                        "data": data.date() if pd.notna(data) else None,
                        "era": None,
                        "fonte": FONTE,
                    }
                ]
            )
            banco.substituir(con, "evento", {"evento_id": eid}, evento)
            sessao = pd.DataFrame([{"sessao_id": sid, "evento_id": eid, "nome": "Race"}])
            banco.substituir(con, "sessao", {"sessao_id": sid}, sessao)
            banco.substituir(con, "participacao", {"evento_id": eid}, tabela_participacao(resultados, eid))
            banco.substituir(con, "resultado", {"sessao_id": sid}, tabela_resultado(resultados, sid))

            voltas = 0
            estado = "ok"
            mensagem = None if quer_voltas else "só resultados"
            if quer_voltas:
                try:
                    _, paginas = todas_as_paginas(
                        ergast.get_lap_times(season=ano, round=int(linha["round"]), limit=LIMITE_POR_PAGINA)
                    )
                    tempos = pd.concat(paginas, ignore_index=True) if paginas else pd.DataFrame()
                    tabela = tabela_voltas(tempos, resultados, sid)
                    voltas = banco.substituir(con, "volta", {"sessao_id": sid}, tabela)
                except RateLimitExceededError:
                    estado = "pendente"
                    mensagem = "limite de 200 chamadas/hora da Jolpica; rode de novo depois de 1 hora"
            elif ano >= PRIMEIRO_ANO_COM_VOLTAS:
                estado = "parcial: sem voltas"

            banco.substituir(con, "ingestao", {"sessao_id": sid, "fonte": FONTE}, _ingestao(sid, estado, voltas, mensagem))
            con.commit()
        except Exception:
            con.rollback()
            raise
        resumo.append({"ano": ano, "estado": estado, "pilotos": len(resultados), "voltas": voltas})
        print(f"{ano} | Race (Jolpica)       | {estado} | {voltas} voltas")
        if estado == "pendente":
            break  # o limite vale para a hora inteira; o resto fica para a próxima execução
    return resumo

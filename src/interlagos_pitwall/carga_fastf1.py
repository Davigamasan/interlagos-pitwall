"""Carga das edições de Interlagos com telemetria (2018 em diante) pelo FastF1.

Para cada sessão grava no DuckDB: evento, sessão, participação, resultado,
voltas, clima e o registro de ingestão. A telemetria do carro e a posição
x/y vão para Parquet em data/telemetria/<ano>/<sessão>/, só com os pilotos
do resultado (os carros de segurança e de resgate, como 241 a 243, ficam de
fora).

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import datetime as dt
import hashlib
from pathlib import Path

import pandas as pd

from interlagos_pitwall import banco, config, edicoes, volume
from interlagos_pitwall.fase0 import classificar

FONTE = "FastF1"


def evento_id(ano: int) -> str:
    return f"{ano}-{config.CIRCUITO_ID}"


def sessao_id(ano: int, nome_sessao: str) -> str:
    return f"{evento_id(ano)}-{config.slug(nome_sessao)}"


def _coluna(tabela: pd.DataFrame, nome: str, padrao=pd.NA) -> pd.Series:
    """Coluna da tabela, ou uma coluna vazia se o FastF1 não a trouxe."""
    if nome in tabela.columns:
        return tabela[nome]
    return pd.Series([padrao] * len(tabela), index=tabela.index, dtype="object")


def _segundos(serie: pd.Series) -> pd.Series:
    return pd.to_timedelta(serie, errors="coerce").dt.total_seconds()


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie, errors="coerce")


def pilotos_validos(resultados: pd.DataFrame, voltas: pd.DataFrame) -> set[str]:
    """Números dos pilotos da sessão: do resultado ou, sem ele, das voltas."""
    for tabela in (resultados, voltas):
        if tabela is not None and not tabela.empty and "DriverNumber" in tabela:
            numeros = {str(n) for n in tabela["DriverNumber"].dropna()}
            if numeros:
                return numeros
    return set()


def tabela_participacao(resultados: pd.DataFrame, eid: str) -> pd.DataFrame:
    if resultados.empty:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "evento_id": eid,
            "piloto_numero": resultados["DriverNumber"].astype(str),
            "piloto_codigo": _coluna(resultados, "Abbreviation"),
            "piloto_nome": _coluna(resultados, "FullName"),
            "equipe": _coluna(resultados, "TeamName"),
        }
    ).drop_duplicates("piloto_numero")


def tabela_resultado(resultados: pd.DataFrame, sid: str) -> pd.DataFrame:
    if resultados.empty:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": resultados["DriverNumber"].astype(str),
            "piloto_codigo": _coluna(resultados, "Abbreviation"),
            "posicao": _numero(_coluna(resultados, "Position")).astype("Int64"),
            "posicao_classificada": _coluna(resultados, "ClassifiedPosition").astype("string"),
            "grid": _numero(_coluna(resultados, "GridPosition")).astype("Int64"),
            "voltas": _numero(_coluna(resultados, "Laps")).astype("Int64"),
            "status": _coluna(resultados, "Status").astype("string"),
            "pontos": _numero(_coluna(resultados, "Points")),
            "fonte": FONTE,
        }
    ).drop_duplicates("piloto_numero")


def tabela_voltas(voltas: pd.DataFrame, sid: str, validos: set[str]) -> pd.DataFrame:
    if voltas.empty:
        return pd.DataFrame()
    voltas = voltas[voltas["DriverNumber"].astype(str).isin(validos)] if validos else voltas
    tabela = pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": voltas["DriverNumber"].astype(str),
            "piloto_codigo": _coluna(voltas, "Driver"),
            "numero": _numero(_coluna(voltas, "LapNumber")).astype("Int64"),
            "tempo_s": _segundos(_coluna(voltas, "LapTime")),
            "setor1_s": _segundos(_coluna(voltas, "Sector1Time")),
            "setor2_s": _segundos(_coluna(voltas, "Sector2Time")),
            "setor3_s": _segundos(_coluna(voltas, "Sector3Time")),
            "composto": _coluna(voltas, "Compound").astype("string"),
            "idade_pneu": _numero(_coluna(voltas, "TyreLife")),
            "pneu_novo": _coluna(voltas, "FreshTyre").astype("boolean"),
            "stint": _numero(_coluna(voltas, "Stint")).astype("Int64"),
            "inicio_s": _segundos(_coluna(voltas, "LapStartTime")),
            "fim_s": _segundos(_coluna(voltas, "Time")),
            "saida_box": _coluna(voltas, "PitOutTime").notna(),
            "entrada_box": _coluna(voltas, "PitInTime").notna(),
            "status_pista": _coluna(voltas, "TrackStatus").astype("string"),
            "posicao": _numero(_coluna(voltas, "Position")).astype("Int64"),
            "apagada": _coluna(voltas, "Deleted").astype("boolean"),
            "precisa": _coluna(voltas, "IsAccurate").astype("boolean"),
            "vel_i1": _numero(_coluna(voltas, "SpeedI1")),
            "vel_i2": _numero(_coluna(voltas, "SpeedI2")),
            "vel_fl": _numero(_coluna(voltas, "SpeedFL")),
            "vel_st": _numero(_coluna(voltas, "SpeedST")),
            "fonte": FONTE,
        }
    )
    tabela = tabela.dropna(subset=["numero"])
    return tabela.drop_duplicates(["piloto_numero", "numero"], keep="last")


def tabela_clima(clima: pd.DataFrame, sid: str) -> pd.DataFrame:
    if clima.empty:
        return pd.DataFrame()
    return pd.DataFrame(
        {
            "sessao_id": sid,
            "instante_s": _segundos(_coluna(clima, "Time")),
            "temp_ar": _numero(_coluna(clima, "AirTemp")),
            "umidade": _numero(_coluna(clima, "Humidity")),
            "pressao": _numero(_coluna(clima, "Pressure")),
            "chuva": _coluna(clima, "Rainfall").astype("boolean"),
            "temp_pista": _numero(_coluna(clima, "TrackTemp")),
            "vento_direcao": _numero(_coluna(clima, "WindDirection")),
            "vento_velocidade": _numero(_coluna(clima, "WindSpeed")),
        }
    )


def resumo_clima(clima: pd.DataFrame) -> dict:
    """Condição da pista: seca (sem chuva), molhada (chuva em metade ou mais) ou mista."""
    if clima.empty or "Rainfall" not in clima:
        return {"condicao": None, "chuva_pct": None, "temp_ar_media": None, "temp_pista_media": None}
    chuva_pct = round(100 * clima["Rainfall"].astype(bool).mean(), 1)
    if chuva_pct == 0:
        condicao = "seca"
    elif chuva_pct >= 50:
        condicao = "molhada"
    else:
        condicao = "mista"
    return {
        "condicao": condicao,
        "chuva_pct": chuva_pct,
        "temp_ar_media": round(float(_numero(_coluna(clima, "AirTemp")).mean()), 1),
        "temp_pista_media": round(float(_numero(_coluna(clima, "TrackTemp")).mean()), 1),
    }


def telemetria(por_piloto: dict | None, sid: str, validos: set[str], tipo: str) -> pd.DataFrame:
    """Telemetria do carro ('carro') ou posição x/y ('posicao'), só dos pilotos válidos."""
    if not por_piloto:
        return pd.DataFrame()
    filtrado = {n: t for n, t in por_piloto.items() if not validos or str(n) in validos}
    tabela = volume.juntar_por_piloto(filtrado)
    if tabela.empty:
        return tabela
    base = pd.DataFrame(
        {
            "sessao_id": sid,
            "piloto_numero": tabela["DriverNumber"].astype(str),
            "instante_s": _segundos(_coluna(tabela, "SessionTime")),
            "data_hora": pd.to_datetime(_coluna(tabela, "Date"), errors="coerce"),
        }
    )
    if tipo == "carro":
        extras = {
            "velocidade": "Speed",
            "rpm": "RPM",
            "marcha": "nGear",
            "acelerador": "Throttle",
            "freio": "Brake",
            "drs": "DRS",
        }
    else:
        extras = {"x": "X", "y": "Y", "z": "Z", "status": "Status"}
    for nome, original in extras.items():
        if original in tabela.columns:
            base[nome] = tabela[original].values
    return base


def gravar_telemetria(carro: pd.DataFrame, posicao: pd.DataFrame, destino: Path) -> str:
    """Grava os Parquet da sessão e devolve um checksum dos arquivos."""
    destino.mkdir(parents=True, exist_ok=True)
    resumo = hashlib.sha256()
    for nome, tabela in (("carro", carro), ("posicao", posicao)):
        arquivo = destino / f"{nome}.parquet"
        if tabela.empty:
            arquivo.unlink(missing_ok=True)
            continue
        tabela.to_parquet(arquivo, compression=volume.COMPRESSAO, index=False)
        resumo.update(arquivo.read_bytes())
    return resumo.hexdigest()[:16]


def gravar_evento(con, ano: int, evento: pd.Series) -> None:
    data = pd.to_datetime(evento.get("EventDate"), errors="coerce")
    linha = pd.DataFrame(
        [
            {
                "evento_id": evento_id(ano),
                "ano": ano,
                "rodada": int(evento.get("RoundNumber")) if pd.notna(evento.get("RoundNumber")) else None,
                "nome": str(evento.get("EventName", "")),
                "circuito_id": config.CIRCUITO_ID,
                "data": data.date() if pd.notna(data) else None,
                "era": config.era_do_ano(ano),
                "fonte": FONTE,
            }
        ]
    )
    banco.substituir(con, "evento", {"evento_id": evento_id(ano)}, linha)


def gravar_sessao(con, ano: int, nome_sessao: str, sessao, pasta_telemetria: Path) -> dict:
    """Grava uma sessão já carregada pelo FastF1. Devolve o registro de ingestão."""
    sid = sessao_id(ano, nome_sessao)
    eid = evento_id(ano)
    tabelas = volume.tabelas_da_sessao(sessao)
    resultados = volume.ler_atributo(sessao, "results")
    resultados = pd.DataFrame(resultados) if resultados is not None else pd.DataFrame()
    validos = pilotos_validos(resultados, tabelas["voltas"])

    voltas = tabela_voltas(tabelas["voltas"], sid, validos)
    carro = telemetria(volume.ler_atributo(sessao, "car_data"), sid, validos, "carro")
    posicao = telemetria(volume.ler_atributo(sessao, "pos_data"), sid, validos, "posicao")
    inicio = pd.to_datetime(getattr(sessao, "date", None), errors="coerce")

    con.begin()
    try:
        linha_sessao = pd.DataFrame(
            [
                {
                    "sessao_id": sid,
                    "evento_id": eid,
                    "nome": nome_sessao,
                    "inicio": inicio if pd.notna(inicio) else None,
                    **resumo_clima(tabelas["clima"]),
                }
            ]
        )
        banco.substituir(con, "sessao", {"sessao_id": sid}, linha_sessao)
        participacao = tabela_participacao(resultados, eid)
        if not participacao.empty:
            existentes = con.execute(
                "SELECT piloto_numero FROM participacao WHERE evento_id = ?", [eid]
            ).df()["piloto_numero"]
            novos = participacao[~participacao["piloto_numero"].isin(existentes)]
            if not novos.empty:
                con.register("_participacao", novos)
                con.execute("INSERT INTO participacao BY NAME SELECT * FROM _participacao")
                con.unregister("_participacao")
        banco.substituir(con, "resultado", {"sessao_id": sid}, tabela_resultado(resultados, sid))
        if voltas.empty:
            # sem voltas no FastF1: as que o OpenF1 completou continuam valendo
            banco.substituir(con, "volta", {"sessao_id": sid, "fonte": FONTE}, voltas)
        else:
            # o FastF1 é a fonte principal: substitui as voltas de qualquer fonte
            banco.substituir(con, "volta", {"sessao_id": sid}, voltas)
            con.execute("DELETE FROM ingestao WHERE sessao_id = ? AND fonte <> ?", [sid, FONTE])
        banco.substituir(con, "clima", {"sessao_id": sid}, tabela_clima(tabelas["clima"], sid))

        checksum = gravar_telemetria(carro, posicao, pasta_telemetria / str(ano) / config.slug(nome_sessao))
        medidas = {
            "voltas": len(voltas),
            "amostras_carro": len(carro),
            "tem_posicao_xy": not posicao.empty,
        }
        registro = {
            "sessao_id": sid,
            "fonte": FONTE,
            "estado": classificar(medidas),
            "voltas": len(voltas),
            "amostras_carro": len(carro),
            "checksum": checksum,
            "coletado_em": dt.datetime.now(),
            "mensagem": None,
        }
        banco.substituir(con, "ingestao", {"sessao_id": sid, "fonte": FONTE}, pd.DataFrame([registro]))
        con.commit()
    except Exception:
        con.rollback()
        raise
    return registro


def registrar_erro(con, sid: str, fonte: str, erro: Exception) -> dict:
    registro = {
        "sessao_id": sid,
        "fonte": fonte,
        "estado": "erro",
        "voltas": 0,
        "amostras_carro": 0,
        "checksum": None,
        "coletado_em": dt.datetime.now(),
        "mensagem": f"{type(erro).__name__}: {erro}"[:500],
    }
    banco.substituir(con, "ingestao", {"sessao_id": sid, "fonte": fonte}, pd.DataFrame([registro]))
    return registro


def carregar_ano(con, ano: int, pasta_telemetria: Path, refazer: bool = False) -> list[dict]:
    """Carrega todas as sessões do GP em Interlagos de um ano."""
    evento = edicoes.evento_interlagos(ano)
    if evento is None:
        print(f"{ano} | sem GP em Interlagos")
        return []
    gravar_evento(con, ano, evento)
    registros = []
    for nome_sessao in edicoes.sessoes_do_evento(evento):
        sid = sessao_id(ano, nome_sessao)
        if not refazer and banco.ja_carregada(con, sid, FONTE):
            print(f"{ano} | {nome_sessao:<20} | já carregada")
            continue
        try:
            sessao = evento.get_session(nome_sessao)
            sessao.load(laps=True, telemetry=True, weather=True, messages=True)
            registro = gravar_sessao(con, ano, nome_sessao, sessao, pasta_telemetria)
        except Exception as erro:
            registro = registrar_erro(con, sid, FONTE, erro)
        registros.append(registro)
        print(f"{ano} | {nome_sessao:<20} | {registro['estado']} | {registro['voltas']} voltas")
    return registros

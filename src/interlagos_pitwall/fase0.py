"""Fase 0 — viabilidade da carga das edições de Interlagos pelo FastF1.

Para cada temporada, localiza o GP em Interlagos, carrega todas as sessões
do fim de semana e registra o que veio (voltas, telemetria, posição x/y,
clima) e quanto ocupa em Parquet. Com --salvar-brutos, grava também a cópia
bruta de cada sessão, com a data da coleta, que a Fase 1 reaproveita.

Uso:
    python -m interlagos_pitwall.fase0 --de 2018 --ate 2026
    python -m interlagos_pitwall.fase0 --de 2025 --ate 2025 --sessoes Race --salvar-brutos
    python -m interlagos_pitwall.fase0 --de 2026 --ate 2026 --login

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

import pandas as pd

from interlagos_pitwall import config, edicoes, volume

COLUNAS_RELATORIO = [
    "ano",
    "evento",
    "sessao",
    "status",
    "segundos_carga",
    "pilotos",
    "voltas",
    "voltas_com_composto_pct",
    "amostras_carro",
    "amostras_posicao",
    "tem_posicao_xy",
    "linhas_clima",
    "bytes_voltas",
    "bytes_carro",
    "bytes_posicao",
    "bytes_clima",
    "bytes_total",
]


def nome_de_pasta(texto: str) -> str:
    """'Practice 1' -> 'practice_1' (nome seguro para pastas)."""
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def classificar(medidas: dict) -> str:
    """Situação da sessão. O FastF1 não lança erro quando a API falha: só avisa
    no log e devolve tabelas vazias. Por isso a situação vem das contagens."""
    if medidas.get("voltas", 0) == 0:
        return "parcial: sem voltas" if medidas.get("amostras_carro", 0) > 0 else "vazio"
    if medidas.get("amostras_carro", 0) == 0:
        return "parcial: sem telemetria"
    if not medidas.get("tem_posicao_xy", False):
        return "parcial: sem posição x/y"
    return "ok"


def salvar_brutos(tabelas: dict[str, pd.DataFrame], destino: Path, metadados: dict) -> None:
    """Grava as tabelas da sessão em Parquet e um JSON com a data da coleta."""
    destino.mkdir(parents=True, exist_ok=True)
    for nome, tabela in tabelas.items():
        if tabela.empty:
            continue
        try:
            tabela.to_parquet(destino / f"{nome}.parquet", compression=volume.COMPRESSAO, index=False)
        except (TypeError, ValueError, ArithmeticError):
            tabela.astype(str).to_parquet(destino / f"{nome}.parquet", compression=volume.COMPRESSAO, index=False)
    (destino / "coleta.json").write_text(json.dumps(metadados, ensure_ascii=False, indent=2), encoding="utf-8")


def medir_ano(ano: int, sessoes_filtro: list[str] | None, pasta_brutos: Path | None) -> list[dict]:
    """Mede todas as sessões do GP em Interlagos de um ano."""
    try:
        evento = edicoes.evento_interlagos(ano)
    except Exception as erro:  # calendário indisponível
        return [{"ano": ano, "evento": "", "sessao": "", "status": f"erro: calendário: {erro}"}]
    if evento is None:
        return [{"ano": ano, "evento": "", "sessao": "", "status": "sem_gp"}]

    nome_evento = str(evento.get("EventName", ""))
    linhas = []
    for nome_sessao in edicoes.sessoes_do_evento(evento):
        if sessoes_filtro and nome_sessao not in sessoes_filtro:
            continue
        linha = {"ano": ano, "evento": nome_evento, "sessao": nome_sessao}
        inicio = time.perf_counter()
        try:
            sessao = evento.get_session(nome_sessao)
            sessao.load(laps=True, telemetry=True, weather=True, messages=False)
            tabelas = volume.tabelas_da_sessao(sessao)
            medidas = volume.medir_tabelas(tabelas)
            linha.update(medidas)
            linha["status"] = classificar(medidas)
            if pasta_brutos is not None and linha["status"] != "vazio":
                salvar_brutos(
                    tabelas,
                    pasta_brutos / str(ano) / nome_de_pasta(nome_sessao),
                    {
                        "ano": ano,
                        "evento": nome_evento,
                        "sessao": nome_sessao,
                        "fonte": "FastF1",
                        "coletado_em": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                    },
                )
        except Exception as erro:
            linha["status"] = f"erro: {type(erro).__name__}: {erro}"
        linha["segundos_carga"] = round(time.perf_counter() - inicio, 1)
        linhas.append(linha)
        print(f"{ano} | {nome_sessao:<20} | {linha['status'][:60]}")
    return linhas


def preparar_login(pedir_login: bool) -> bool:
    """Decide se a carga usa a conta F1 e evita que o FastF1 trave pedindo senha.

    Desde outubro de 2026 a F1 exige login nas suas APIs de dados, e o FastF1
    (3.9 em diante) pede e-mail e senha no terminal a cada requisição sem
    token. Sem --login e sem F1_USERNAME/F1_PASSWORD, a entrada do terminal é
    desligada: o FastF1 segue sem login e a sessão aparece como vazio ou
    parcial no relatório, que é justamente o que a Fase 0 quer medir.
    """
    tem_credenciais = bool(os.environ.get("F1_USERNAME") and os.environ.get("F1_PASSWORD"))
    if pedir_login or tem_credenciais:
        print("Conta F1: login ativado (o token fica salvo por alguns dias).")
        return True

    sys.stdin = io.StringIO()
    # O aviso de login se repetiria a cada requisição; basta o aviso abaixo
    logging.getLogger("fastf1.fastf1.internals.f1account.transport").setLevel(logging.ERROR)
    print("Conta F1: sem login. Use --login se tiver F1TV Access.")
    return False


def montar_relatorio(linhas: list[dict]) -> pd.DataFrame:
    """Organiza as linhas medidas nas colunas fixas do relatório."""
    relatorio = pd.DataFrame(linhas)
    for coluna in COLUNAS_RELATORIO:
        if coluna not in relatorio:
            relatorio[coluna] = pd.NA
    return relatorio[COLUNAS_RELATORIO]


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fase 0: viabilidade da carga das edições de Interlagos.")
    parser.add_argument("--de", type=int, default=config.PRIMEIRA_TEMPORADA_TELEMETRIA)
    parser.add_argument("--ate", type=int, default=dt.date.today().year)
    parser.add_argument("--sessoes", nargs="*", help='ex.: --sessoes Qualifying Race (padrão: todas)')
    parser.add_argument("--salvar-brutos", action="store_true", help="grava a cópia bruta de cada sessão")
    parser.add_argument(
        "--login",
        action="store_true",
        help="deixa o FastF1 pedir e-mail e senha da conta F1 (F1TV Access ou superior)",
    )
    args = parser.parse_args(argumentos)

    import fastf1

    pastas = config.garantir_pastas()
    fastf1.Cache.configure(cache_dir=str(pastas["cache"]))
    fastf1.set_log_level("WARNING")
    com_login = preparar_login(args.login)

    linhas: list[dict] = []
    for ano in range(args.de, args.ate + 1):
        linhas.extend(medir_ano(ano, args.sessoes, pastas["brutos"] if args.salvar_brutos else None))

    relatorio = montar_relatorio(linhas)
    destino_csv = pastas["relatorios"] / "fase0_viabilidade.csv"
    destino_md = pastas["relatorios"] / "fase0_resumo.md"
    relatorio.to_csv(destino_csv, index=False, encoding="utf-8-sig")
    destino_md.write_text(volume.gerar_resumo(relatorio, com_login=com_login), encoding="utf-8-sig")
    print(f"\nRelatório: {destino_csv}\nResumo:    {destino_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

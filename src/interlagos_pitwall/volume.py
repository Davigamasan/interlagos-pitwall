"""Mede o que cada sessão carregada pelo FastF1 contém e quanto ocupa em Parquet.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import io

import pandas as pd

COMPRESSAO = "zstd"


def tamanho_parquet(tabela: pd.DataFrame | None) -> int:
    """Tamanho em bytes da tabela gravada em Parquet comprimido (0 se vazia)."""
    if tabela is None or tabela.empty:
        return 0
    buffer = io.BytesIO()
    try:
        pd.DataFrame(tabela).to_parquet(buffer, compression=COMPRESSAO, index=False)
    except (TypeError, ValueError, ArithmeticError):
        # Colunas de tipo misto: grava como texto, só para medir
        texto = pd.DataFrame(tabela).astype(str)
        buffer = io.BytesIO()
        texto.to_parquet(buffer, compression=COMPRESSAO, index=False)
    return buffer.getbuffer().nbytes


def juntar_por_piloto(por_piloto: dict | None) -> pd.DataFrame:
    """Junta o dicionário {número do piloto: telemetria} numa só tabela."""
    if not por_piloto:
        return pd.DataFrame()
    partes = []
    for numero, tabela in por_piloto.items():
        if tabela is None or len(tabela) == 0:
            continue
        parte = pd.DataFrame(tabela).copy()
        parte.insert(0, "DriverNumber", str(numero))
        partes.append(parte)
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def _tabela_ou_vazia(sessao, atributo: str):
    """Lê um atributo da sessão; devolve vazio se o FastF1 não o carregou."""
    try:
        valor = getattr(sessao, atributo)
    except Exception:  # o FastF1 lança DataNotLoadedError quando falta o dado
        return None
    return valor


def tabelas_da_sessao(sessao) -> dict[str, pd.DataFrame]:
    """Voltas, telemetria do carro, posição (x/y) e clima de uma sessão."""
    voltas = _tabela_ou_vazia(sessao, "laps")
    clima = _tabela_ou_vazia(sessao, "weather_data")
    return {
        "voltas": pd.DataFrame(voltas) if voltas is not None else pd.DataFrame(),
        "carro": juntar_por_piloto(_tabela_ou_vazia(sessao, "car_data")),
        "posicao": juntar_por_piloto(_tabela_ou_vazia(sessao, "pos_data")),
        "clima": pd.DataFrame(clima) if clima is not None else pd.DataFrame(),
    }


def medir_tabelas(tabelas: dict[str, pd.DataFrame]) -> dict:
    """Contagens e tamanhos que a Fase 0 registra para cada sessão."""
    voltas = tabelas["voltas"]
    carro = tabelas["carro"]
    posicao = tabelas["posicao"]
    clima = tabelas["clima"]

    if not voltas.empty and "Compound" in voltas:
        com_composto = voltas["Compound"].notna() & (voltas["Compound"].astype(str).str.upper() != "UNKNOWN")
        pct_composto = round(100 * com_composto.mean(), 1)
    else:
        pct_composto = 0.0

    pilotos = voltas["Driver"].nunique() if "Driver" in voltas else 0
    tem_xy = {"X", "Y"}.issubset(posicao.columns) and not posicao.empty

    medidas = {
        "pilotos": int(pilotos),
        "voltas": int(len(voltas)),
        "voltas_com_composto_pct": pct_composto,
        "amostras_carro": int(len(carro)),
        "amostras_posicao": int(len(posicao)),
        "tem_posicao_xy": bool(tem_xy),
        "linhas_clima": int(len(clima)),
    }
    total = 0
    for nome, tabela in tabelas.items():
        tamanho = tamanho_parquet(tabela)
        medidas[f"bytes_{nome}"] = tamanho
        total += tamanho
    medidas["bytes_total"] = total
    return medidas


def gerar_resumo(relatorio: pd.DataFrame, com_login: bool | None = None) -> str:
    """Resumo em Markdown do relatório da Fase 0, por ano."""
    linhas = ["# Resultado da Fase 0 — viabilidade da carga de Interlagos", ""]
    if com_login is not None:
        linhas += [f"Conta F1 (F1TV): {'usada' if com_login else 'não usada'}.", ""]
    linhas += [
        "| Ano | Sessões ok | Sessões com problema | Voltas | Posição x/y | Tamanho (MB) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    if relatorio.empty:
        return "\n".join(linhas + ["", "Nenhuma sessão medida."]) + "\n"

    status = relatorio["status"].astype(str)
    for ano, grupo in relatorio.groupby("ano", sort=True):
        status_ano = status.loc[grupo.index]
        if (status_ano == "sem_gp").all():
            linhas.append(f"| {ano} | sem GP em Interlagos | – | – | – | – |")
            continue
        ok = grupo[status_ano == "ok"]
        problemas = int((status_ano != "ok").sum())
        voltas = int(pd.to_numeric(ok["voltas"], errors="coerce").fillna(0).sum())
        xy = "sim" if len(ok) and ok["tem_posicao_xy"].astype(bool).all() else "não"
        mb = pd.to_numeric(ok["bytes_total"], errors="coerce").fillna(0).sum() / 1_000_000
        linhas.append(f"| {ano} | {len(ok)} | {problemas} | {voltas} | {xy} | {mb:.1f} |")

    ok = relatorio[status == "ok"]
    if not ok.empty:
        bytes_por_ano = pd.to_numeric(ok["bytes_total"], errors="coerce").groupby(ok["ano"]).sum()
        linhas += ["", f"Média por edição: {bytes_por_ano.mean() / 1_000_000:.1f} MB em Parquet (zstd)."]
    if ((status != "ok") & (status != "sem_gp")).any():
        linhas += [
            "",
            "Sessões com problema (erro, vazio ou parcial): veja a coluna status em fase0_viabilidade.csv.",
        ]
    return "\n".join(linhas) + "\n"

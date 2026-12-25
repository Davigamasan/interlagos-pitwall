"""Extrai a tabela do relatório da FIA "PU Elements used per Driver up to now".

O relatório do delegado técnico sai a cada GP, em PDF, com a contagem
acumulada de cada elemento da unidade de potência por piloto. As siglas mudam
com o regulamento (MGU-H até 2025; PU-ANC desde 2026), então as colunas são
lidas do próprio cabeçalho e convertidas para as siglas canônicas do projeto.

Uso:
    python -m interlagos_pitwall.fia_pu relatorio.pdf --ano 2025 --evento "Sao Paulo"

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from interlagos_pitwall import config

# Siglas como aparecem nos relatórios -> siglas canônicas do projeto
ALIASES = {
    "ICE": "ICE",
    "TC": "TC",
    "MGU-H": "MGU-H",
    "MGUH": "MGU-H",
    "MGU-K": "MGU-K",
    "MGUK": "MGU-K",
    "ES": "ES",
    "CE": "CE",
    "PU-CE": "CE",
    "EX": "EX",
    "EXH": "EX",
    "PU-ANC": "PU-ANC",
    "ANC": "PU-ANC",
}

MINIMO_SIGLAS_CABECALHO = 4


def normalizar_sigla(texto: str | None) -> str | None:
    """Converte a sigla do relatório para a sigla canônica (ou None)."""
    if texto is None:
        return None
    chave = re.sub(r"\s+", "", str(texto)).upper()
    return ALIASES.get(chave)


def _limpar(celula) -> str:
    return re.sub(r"\s+", " ", str(celula or "")).strip()


def tabela_de_linhas(linhas: list[list]) -> pd.DataFrame:
    """Monta a tabela a partir das linhas extraídas do PDF (células já separadas).

    O cabeçalho é a primeira linha com pelo menos quatro siglas de elementos.
    As colunas antes da primeira sigla são número, carro e piloto.
    """
    cabecalho_idx = None
    colunas_siglas: list[tuple[int, str]] = []
    for idx, linha in enumerate(linhas):
        siglas = [(pos, normalizar_sigla(celula)) for pos, celula in enumerate(linha)]
        siglas = [(pos, sigla) for pos, sigla in siglas if sigla]
        if len(siglas) >= MINIMO_SIGLAS_CABECALHO:
            cabecalho_idx, colunas_siglas = idx, siglas
            break
    if cabecalho_idx is None:
        return pd.DataFrame()

    primeira_sigla = colunas_siglas[0][0]
    registros = []
    for linha in linhas[cabecalho_idx + 1 :]:
        celulas = [_limpar(celula) for celula in linha]
        if not celulas or not re.fullmatch(r"\d{1,2}", celulas[0]):
            continue
        texto = [c for c in celulas[1:primeira_sigla] if c]
        registro = {
            "numero": int(celulas[0]),
            "carro": texto[0] if len(texto) >= 1 else "",
            "piloto": texto[-1] if len(texto) >= 2 else "",
        }
        try:
            for pos, sigla in colunas_siglas:
                registro[sigla] = int(celulas[pos])
        except (IndexError, ValueError):
            continue
        registros.append(registro)
    return pd.DataFrame(registros)


def siglas_do_texto(texto: str) -> tuple[list[str], int | None]:
    """Siglas do cabeçalho no texto corrido e o índice da linha onde ele está.

    O cabeçalho é a primeira linha que termina com quatro ou mais siglas
    seguidas (ex.: "N° Car Driver ICE TC MGU-H MGU-K ES CE EX").
    """
    for idx, linha in enumerate(texto.splitlines()):
        finais: list[str] = []
        for token in reversed(linha.split()):
            sigla = normalizar_sigla(token)
            if not sigla:
                break
            finais.append(sigla)
        if len(finais) >= MINIMO_SIGLAS_CABECALHO:
            return list(reversed(finais)), idx
    return [], None


def tabela_com_siglas(linhas: list[list], siglas: list[str]) -> pd.DataFrame:
    """Lê linhas de tabela sem cabeçalho: as últimas células são as contagens."""
    quantidade = len(siglas)
    registros = []
    for linha in linhas:
        celulas = [_limpar(celula) for celula in linha]
        if len(celulas) < quantidade + 2 or not re.fullmatch(r"\d{1,2}", celulas[0]):
            continue
        try:
            valores = [int(c) for c in celulas[-quantidade:]]
        except ValueError:
            continue
        texto = [c for c in celulas[1:-quantidade] if c]
        registro = {
            "numero": int(celulas[0]),
            "carro": texto[0] if len(texto) >= 1 else "",
            "piloto": texto[-1] if len(texto) >= 2 else "",
        }
        registro.update(dict(zip(siglas, valores)))
        registros.append(registro)
    return pd.DataFrame(registros)


def extrair_de_texto(texto: str) -> pd.DataFrame:
    """Plano B: lê a tabela do texto corrido do PDF.

    Sem as células separadas não dá para dividir carro e piloto com segurança,
    então os dois ficam juntos na coluna carro_piloto.
    """
    linhas = texto.splitlines()
    siglas, inicio = siglas_do_texto(texto)
    if inicio is None:
        return pd.DataFrame()

    padrao = re.compile(
        r"^\s*(\d{1,2})\s+(.+?)\s+((?:\d+\s+){%d}\d+)\s*$" % (len(siglas) - 1)
    )
    registros = []
    for linha in linhas[inicio + 1 :]:
        achado = padrao.match(linha)
        if not achado:
            continue
        valores = [int(v) for v in achado.group(3).split()]
        registro = {"numero": int(achado.group(1)), "carro_piloto": achado.group(2).strip()}
        registro.update(dict(zip(siglas, valores)))
        registros.append(registro)
    return pd.DataFrame(registros)


def extrair_pdf(caminho: str | Path) -> pd.DataFrame:
    """Lê o PDF da FIA em três tentativas, da mais confiável para a menos.

    1. Tabelas do pdfplumber com cabeçalho de siglas.
    2. Tabelas sem cabeçalho, com as siglas lidas do texto da página.
    3. Só o texto corrido (carro e piloto ficam juntos).
    """
    import pdfplumber

    linhas: list[list] = []
    paginas = []
    with pdfplumber.open(caminho) as pdf:
        for pagina in pdf.pages:
            for tabela in pagina.extract_tables():
                linhas.extend(tabela)
            paginas.append(pagina.extract_text() or "")
    texto = "\n".join(paginas)

    resultado = tabela_de_linhas(linhas)
    if resultado.empty and linhas:
        siglas, _ = siglas_do_texto(texto)
        if siglas:
            resultado = tabela_com_siglas(linhas, siglas)
    if resultado.empty:
        resultado = extrair_de_texto(texto)
    return resultado


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extrai o relatório de PU da FIA para CSV.")
    parser.add_argument("pdf", type=Path, help="caminho do PDF baixado do site da FIA")
    parser.add_argument("--ano", type=int, required=True)
    parser.add_argument("--evento", default="Sao Paulo")
    args = parser.parse_args(argumentos)

    tabela = extrair_pdf(args.pdf)
    if tabela.empty:
        print("Nenhuma tabela de elementos encontrada no PDF.")
        return 1

    tabela.insert(0, "evento", args.evento)
    tabela.insert(0, "ano", args.ano)
    destino = config.garantir_pastas()["processados"] / f"pu_elementos_{args.ano}.csv"
    tabela.to_csv(destino, index=False, encoding="utf-8-sig")
    print(tabela.to_string(index=False))
    print(f"\n{len(tabela)} pilotos gravados em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Validação da Fase 1: as voltas gravadas batem com o resultado oficial?

Para cada piloto de corrida ou Sprint com número de voltas no resultado,
compara esse número com as voltas gravadas no banco.

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import pandas as pd

from interlagos_pitwall import banco

CONSULTA = """
WITH gravadas AS (
    SELECT sessao_id, piloto_numero, COUNT(*) AS voltas_no_banco
    FROM volta
    GROUP BY sessao_id, piloto_numero
)
SELECT
    e.ano,
    s.nome AS sessao,
    r.sessao_id,
    r.piloto_numero,
    r.piloto_codigo,
    r.voltas AS voltas_oficiais,
    COALESCE(g.voltas_no_banco, 0) AS voltas_no_banco
FROM resultado r
JOIN sessao s USING (sessao_id)
LEFT JOIN evento e USING (evento_id)
LEFT JOIN gravadas g USING (sessao_id, piloto_numero)
WHERE r.voltas IS NOT NULL AND r.voltas > 0
  AND EXISTS (SELECT 1 FROM volta v WHERE v.sessao_id = r.sessao_id)
ORDER BY e.ano, s.nome, r.piloto_numero
"""


def validar_voltas(con) -> pd.DataFrame:
    """Uma linha por piloto e sessão, com a diferença entre banco e resultado."""
    tabela = con.execute(CONSULTA).df()
    tabela["diferenca"] = tabela["voltas_no_banco"] - tabela["voltas_oficiais"]
    tabela["bate"] = tabela["diferenca"] == 0
    return tabela


def resumo_validacao(tabela: pd.DataFrame) -> pd.DataFrame:
    """Por sessão: pilotos conferidos, quantos batem e a maior diferença."""
    if tabela.empty:
        return pd.DataFrame(columns=["ano", "sessao", "pilotos", "batem", "maior_diferenca"])
    return (
        tabela.groupby(["ano", "sessao"], as_index=False, dropna=False)
        .agg(pilotos=("piloto_numero", "count"), batem=("bate", "sum"), maior_diferenca=("diferenca", lambda d: int(d.abs().max())))
        .sort_values(["ano", "sessao"])
    )


def gerar_resumo(con, validacao: pd.DataFrame) -> str:
    """Resumo em Markdown da Fase 1: contagens, ingestão e validação."""
    linhas = ["# Resultado da Fase 1 — carga histórica", "", "## Linhas por tabela", ""]
    linhas += ["| Tabela | Linhas |", "| --- | --- |"]
    for tabela, quantidade in banco.contagens(con).items():
        linhas.append(f"| {tabela} | {quantidade} |")

    ingestao = con.execute(
        "SELECT fonte, estado, COUNT(*) AS sessoes, SUM(voltas) AS voltas FROM ingestao "
        "GROUP BY fonte, estado ORDER BY fonte, estado"
    ).df()
    linhas += ["", "## Ingestão por fonte", "", "| Fonte | Situação | Sessões | Voltas |", "| --- | --- | --- | --- |"]
    for _, linha in ingestao.iterrows():
        linhas.append(f"| {linha['fonte']} | {linha['estado']} | {int(linha['sessoes'])} | {int(linha['voltas'] or 0)} |")

    resumo = resumo_validacao(validacao)
    linhas += ["", "## Voltas no banco x resultado oficial", ""]
    if resumo.empty:
        linhas.append("Nenhuma corrida com voltas para conferir.")
    else:
        linhas += ["| Ano | Sessão | Pilotos | Batem | Maior diferença |", "| --- | --- | --- | --- | --- |"]
        for _, linha in resumo.iterrows():
            linhas.append(
                f"| {linha['ano']} | {linha['sessao']} | {linha['pilotos']} | {linha['batem']} | {linha['maior_diferenca']} |"
            )
        total = len(validacao)
        batem = int(validacao["bate"].sum())
        linhas += ["", f"No total, {batem} de {total} pilotos ({100 * batem / total:.1f}%) têm as voltas iguais às do resultado."]
    return "\n".join(linhas) + "\n"

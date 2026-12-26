"""Fase 1 — carga histórica de Interlagos no DuckDB + Parquet.

Etapas, na ordem:
1. Edições com telemetria (2018 em diante) pelo FastF1.
2. Sessões sem voltas completadas pelo OpenF1 (Sprints de 2023 e 2024).
3. Edições anteriores pela Jolpica: resultados e, com --voltas-historicas,
   tempos de volta de 1996 a 2017.
4. Validação das voltas contra o resultado oficial e resumo.

Sessões já carregadas com sucesso são puladas; use --refazer para repetir.

Uso:
    python -m interlagos_pitwall.fase1
    python -m interlagos_pitwall.fase1 --voltas-historicas
    python -m interlagos_pitwall.fase1 --de 2026 --ate 2026 --refazer

Autor: Davi Gama dos Santos
Última atualização: 25/12/2026
"""

from __future__ import annotations

import argparse
import datetime as dt

from interlagos_pitwall import banco, carga_fastf1, config, historico, openf1, validacao
from interlagos_pitwall.fase0 import preparar_login


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fase 1: carga histórica de Interlagos no DuckDB.")
    parser.add_argument("--de", type=int, default=config.PRIMEIRA_TEMPORADA_TELEMETRIA)
    parser.add_argument("--ate", type=int, default=dt.date.today().year)
    parser.add_argument("--voltas-historicas", action="store_true", help="tempos de volta de 1996 a 2017 (Jolpica)")
    parser.add_argument("--sem-historico", action="store_true", help="pula as edições anteriores a 2018")
    parser.add_argument("--sem-openf1", action="store_true", help="não completa sessões sem voltas pelo OpenF1")
    parser.add_argument("--refazer", action="store_true", help="carrega de novo sessões que já estão no banco")
    parser.add_argument("--login", action="store_true", help="deixa o FastF1 pedir a conta F1 (F1TV Access)")
    args = parser.parse_args(argumentos)

    import fastf1
    from fastf1.ergast import Ergast

    pastas = config.garantir_pastas()
    fastf1.Cache.configure(cache_dir=str(pastas["cache"]))
    fastf1.set_log_level("ERROR")
    preparar_login(args.login)

    con = banco.conectar()
    print(f"Banco: {config.caminho_banco()}\n")

    print("== 1. FastF1 (2018 em diante)")
    for ano in range(max(args.de, config.PRIMEIRA_TEMPORADA_TELEMETRIA), args.ate + 1):
        try:
            carga_fastf1.carregar_ano(con, ano, pastas["telemetria"], refazer=args.refazer)
        except Exception as erro:
            print(f"{ano} | erro ao ler o calendário: {type(erro).__name__}: {erro}")

    if not args.sem_openf1:
        print("\n== 2. OpenF1 (sessões sem voltas)")
        openf1.completar(con)

    if not args.sem_historico:
        print("\n== 3. Jolpica (edições até 2017)")
        try:
            historico.carregar_historico(con, Ergast(), com_voltas=args.voltas_historicas, refazer=args.refazer)
        except Exception as erro:
            print(f"Histórico interrompido: {type(erro).__name__}: {erro}")

    print("\n== 4. Validação")
    banco.criar_visoes_telemetria(con, pastas["telemetria"])
    tabela = validacao.validar_voltas(con)
    destino_csv = pastas["relatorios"] / "fase1_validacao.csv"
    destino_md = pastas["relatorios"] / "fase1_resumo.md"
    tabela.to_csv(destino_csv, index=False, encoding="utf-8-sig")
    destino_md.write_text(validacao.gerar_resumo(con, tabela), encoding="utf-8-sig")
    con.close()
    print(f"Validação: {destino_csv}\nResumo:    {destino_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

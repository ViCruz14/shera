"""
dedupe_csv.py — consolida registros duplicados no CSV gerado pelo scraper.

Uso:
    python dedupe_csv.py --input decisoes_tjsp.csv --output decisoes_tjsp_dedupe.csv

Regras de deduplicação:
  • Chave de igualdade: (numero_processo, data_julgamento, ementa)
  • Se mais de um registro compartilha essa chave, eles são considerados
    o MESMO documento. O script:
      – mantém os demais campos da primeira ocorrência (classe, relator…)
      – agrupa todos os valores distintos de "termo_busca" (case‑sensitive)
        e grava o resultado na coluna "termos_busca" (separados por "; ").
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List, Set


def dedupe_csv(input_path: Path, output_path: Path) -> None:
    """Lê *input_path*, consolida duplicados e grava *output_path*."""
    deduped: Dict[tuple[str, str, str], dict] = {}
    term_sets: Dict[tuple[str, str, str], Set[str]] = {}

    with input_path.open(newline="", encoding="utf-8") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            key = (
                row["numero_processo"],
                row["data_julgamento"],
                row["ementa"],
            )
            term = row.get("termo_busca", "").strip()
            if key not in deduped:
                deduped[key] = row
                term_sets[key] = {term} if term else set()
            else:
                term_sets[key].add(term)

    # atualizar registros com termos agregados
    for key, record in deduped.items():
        termos = sorted(filter(None, term_sets[key]))
        record["termos_busca"] = "; ".join(termos)
        # remove coluna antiga se existir
        record.pop("termo_busca", None)

    # determinar cabeçalho de saída
    fieldnames: List[str] = list(next(iter(deduped.values())).keys())

    with output_path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(deduped.values())


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Deduplica decisões TJ‑SP no CSV")
    parser.add_argument("--input", "-i", type=Path, required=True, help="CSV original gerado pelo scraper")
    parser.add_argument("--output", "-o", type=Path, required=True, help="CSV deduplicado")
    args = parser.parse_args()

    dedupe_csv(args.input, args.output)
    print(f"Arquivo deduplicado salvo em: {args.output}")

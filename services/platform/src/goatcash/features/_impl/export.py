"""Miesięczny eksport cech do Parquet (E5-2) i sprawdzenie eksportu (E5-6).

Roadmapa E5, zakres 5: „eksport miesięczny Parquet na R2 do treningów (DuckDB czyta
bezpośrednio)”; tabela „Testy”: „odczyt Parquet z R2 w DuckDB i porównanie z bazą: identyczna
liczba wierszy i suma kontrolna”.

Plik `<zbiór>-<wersja>-<RRRR-MM>.parquet` (format długi jak `feature_values`: base, quote,
feature, as_of, data_cutoff, value, status; posortowany, kompresja zstd) i manifest JSON obok:
liczba wierszy, skrót treści (`values_digest`: bity każdej wartości, statusy i klucze, ten sam
co w teście „dwa przeliczenia bit w bit”) i SHA-256 pliku. Miesiąc = chwile `as_of` z
[pierwszy dzień miesiąca 00:00 UTC, pierwszy dzień następnego). Wysyłka na R2 wymaga osobnego
bucketa i tokenu (Terraform, konto właściciela): do tego czasu eksport trafia do katalogu
wskazanego w poleceniu.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from goatcash.features._impl.service import values_digest
from goatcash.features._impl.store import LONG_SCHEMA

KEY = ["base", "quote", "feature", "as_of"]


@dataclass(frozen=True, slots=True)
class ExportManifest:
    feature_set: str
    version: str
    month: str  # RRRR-MM
    rows: int
    content_digest: str
    file_sha256: str
    file: str


def month_range(month: str) -> tuple[int, int]:
    """`RRRR-MM` → [początek miesiąca, początek następnego) w ms UTC."""
    year, mon = (int(x) for x in month.split("-"))
    start = datetime(year, mon, 1, tzinfo=UTC)
    end = datetime(year + (mon == 12), 1 if mon == 12 else mon + 1, 1, tzinfo=UTC)  # noqa: PLR2004
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def month_frame(values: pl.DataFrame, month: str) -> pl.DataFrame:
    start, end = month_range(month)
    return (
        values.filter((pl.col("as_of") >= start) & (pl.col("as_of") < end))
        .select(list(LONG_SCHEMA))
        .sort(KEY)
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_month(
    values: pl.DataFrame, *, feature_set: str, version: str, month: str, out_dir: Path
) -> ExportManifest:
    """Zapisuje Parquet miesiąca i manifest; zwraca manifest (także gdy miesiąc jest pusty)."""
    frame = month_frame(values, month)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{feature_set}-{version}-{month}.parquet"
    path = out_dir / name
    frame.write_parquet(path, compression="zstd", statistics=True)
    manifest = ExportManifest(
        feature_set=feature_set,
        version=version,
        month=month,
        rows=frame.height,
        content_digest=values_digest(frame),
        file_sha256=_sha256(path),
        file=name,
    )
    (out_dir / f"{name}.manifest.json").write_text(
        json.dumps(asdict(manifest), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def read_export(path: Path) -> pl.DataFrame:
    """Plik eksportu z powrotem w formacie długim, posortowany (Polars)."""
    return pl.read_parquet(path).select(list(LONG_SCHEMA)).sort(KEY)


def check_export(path: Path, manifest: ExportManifest, expected: pl.DataFrame) -> list[str]:
    """Niezgodności eksportu z manifestem i z danymi źródła (pusta lista = zgodny)."""
    problems: list[str] = []
    if _sha256(path) != manifest.file_sha256:
        problems.append("SHA-256 pliku różny od manifestu")
    got = read_export(path)
    want = month_frame(expected, manifest.month)
    if got.height != manifest.rows or want.height != manifest.rows:
        problems.append(f"wiersze: plik {got.height}, manifest {manifest.rows}, baza {want.height}")
    if (
        values_digest(got) != manifest.content_digest
        or values_digest(want) != manifest.content_digest
    ):
        problems.append("skrót treści różny (plik, manifest, baza)")
    return problems

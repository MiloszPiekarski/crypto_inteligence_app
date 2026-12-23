"""Eksport miesięczny cech do Parquet (E5-2) i sprawdzenie eksportu (E5-6).

- plik czytany przez DuckDB (jak trening): ta sama liczba wierszy i ta sama suma kontrolna
  co dane źródła z tego miesiąca (także NaN ze statusem, bit w bit);
- manifest: wiersze, skrót treści, SHA-256 pliku; podmieniony plik albo inne dane = niezgodność;
- granice miesiąca: `as_of` z [1. dzień 00:00 UTC, 1. dzień następnego), grudzień → styczeń.
"""

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import polars as pl
from fs_helpers import BTC, ETH, T0, H, gbm_bars

from goatcash.features._impl.export import check_export, export_month, month_range, read_export
from goatcash.features.api import InMemoryRefSource, recompute_history, values_digest

N = 24 * 75  # od 1.01.2024: styczeń, luty i część marca


def history() -> pl.DataFrame:
    refs = InMemoryRefSource({BTC: gbm_bars(N, seed=3), ETH: gbm_bars(N, seed=4)})
    return recompute_history(refs, until_ms=T0 + N * H)


def test_month_range_boundaries() -> None:
    assert month_range("2024-02") == (1_706_745_600_000, 1_709_251_200_000)
    start, end = month_range("2024-12")
    assert (end - start) // H == 31 * 24


def test_export_read_in_duckdb_matches_source(tmp_path: Path) -> None:
    values = history()
    manifest = export_month(
        values, feature_set="fs-1p", version="v", month="2024-02", out_dir=tmp_path
    )
    path = tmp_path / manifest.file
    start, end = month_range("2024-02")
    want = values.filter((pl.col("as_of") >= start) & (pl.col("as_of") < end))
    assert manifest.rows == want.height > 0
    con = duckdb.connect()
    rows = con.execute(
        "SELECT base, quote, feature, as_of, data_cutoff, value, status FROM read_parquet(?) "
        "ORDER BY base, quote, feature, as_of",
        [str(path)],
    ).fetchall()
    assert len(rows) == manifest.rows
    duck = pl.DataFrame(rows, schema=list(want.columns), orient="row")
    assert (
        values_digest(duck)
        == manifest.content_digest
        == values_digest(want.sort(["base", "quote", "feature", "as_of"]))
    )
    assert any(math.isnan(r[5]) for r in rows)  # NaN ze statusem zachowany
    assert check_export(path, manifest, values) == []


def test_tampered_file_or_different_source_is_detected(tmp_path: Path) -> None:
    values = history()
    manifest = export_month(
        values, feature_set="fs-1p", version="v", month="2024-01", out_dir=tmp_path
    )
    path = tmp_path / manifest.file
    changed = values.with_columns(
        pl.when(pl.col("as_of") == pl.col("as_of").max())
        .then(0.0)
        .otherwise(pl.col("value"))
        .alias("value")
    )
    assert check_export(path, manifest, values) == []
    altered = read_export(path).with_columns((pl.col("value") * 1.0).alias("value"))
    altered.head(10).write_parquet(path)
    assert "SHA-256 pliku różny od manifestu" in check_export(path, manifest, values)
    path2 = tmp_path / "again"
    m2 = export_month(values, feature_set="fs-1p", version="v", month="2024-03", out_dir=path2)
    assert check_export(path2 / m2.file, m2, changed)  # baza zmieniona po eksporcie

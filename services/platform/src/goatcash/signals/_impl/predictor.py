"""Pewność modelu sygnałów na żywo (ADR-0011, E19a, pkt 2, 3 i 8).

Cechy `fs-1p` każdej pary liczy ten sam kod co w treningu (`features_at` na
`MarketView(as_of)`, status inny niż `ok` = NaN, jak `build_dataset`), potem
`cross_section` (rangi i kontekst BTC z tej samej chwili). Kolumny modelu wybierane są po
nazwach z manifestu artefaktu. Cena i σ 1 h z tych samych świec (`market_from_closes`).
Za mało cech z wartością (mniej niż 90%) albo brak świec: para pominięta (brak sygnału).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np

from goatcash.features.api import FEATURE_NAMES, MarketView, Pair, RefCandleSource, features_at
from goatcash.signals._impl.catalog import SignalType
from goatcash.signals._impl.features import cross_section
from goatcash.signals._impl.job import Market, market_from_closes
from goatcash.signals._impl.model import SignalModel

MIN_FEATURE_SHARE = 0.9  # audyt 13.12.2026: prognoza tylko przy prawie pełnych cechach
BTC = "BTC"


class ModelPredictor:
    def __init__(
        self,
        source: RefCandleSource,
        pairs: Sequence[Pair],
        models: Mapping[tuple[str, str], SignalModel],
    ) -> None:
        if not any(p.base == BTC for p in pairs):
            raise ValueError("lista par bez BTC (kontekst BTC)")
        self.source = source
        self.pairs = tuple(sorted(pairs, key=lambda p: (p.base, p.quote)))
        self.models = dict(models)
        self._cache: tuple[int, np.ndarray, tuple[str, ...], dict[str, Market]] | None = None

    def _snapshot(self, as_of_ms: int) -> tuple[np.ndarray, tuple[str, ...], dict[str, Market]]:
        if self._cache is not None and self._cache[0] == as_of_ms:
            return self._cache[1], self._cache[2], self._cache[3]
        view = MarketView(self.source, as_of_ms)
        rows: list[list[float]] = []
        markets: dict[str, Market] = {}
        for pair in self.pairs:
            fv = features_at(view, pair)
            rows.append(
                [fv.values[n] if fv.statuses[n] == "ok" else math.nan for n in FEATURE_NAMES]
            )
            bars = view.bars(pair)
            closes = [float(c) for c in bars["close"].to_list()]
            m = market_from_closes(closes, [int(t) for t in bars["ts"].to_list()])
            if m is not None:
                markets[str(pair)] = m
        x = np.asarray(rows, dtype=np.float64)
        n = len(self.pairs)
        btc = next(i for i, p in enumerate(self.pairs) if p.base == BTC)
        full, names = cross_section(
            np.full(n, as_of_ms, dtype=np.int64),
            np.arange(n, dtype=np.int64),
            x,
            FEATURE_NAMES,
            btc,
        )
        self._cache = (as_of_ms, full, names, markets)
        return full, names, markets

    def market(self, as_of_ms: int) -> Mapping[str, Market]:
        return self._snapshot(as_of_ms)[2]

    def confidences(self, t: SignalType, as_of_ms: int) -> Mapping[str, float]:
        model = self.models.get((t.key, t.side))
        if model is None:
            return {}
        full, names, _ = self._snapshot(as_of_ms)
        col = {n: i for i, n in enumerate(names)}
        missing = [n for n in model.feature_names if n not in col]
        if missing:
            raise ValueError(f"model wymaga cech spoza zbioru: {missing}")
        x = full[:, [col[n] for n in model.feature_names]]
        p = model.predict(x)
        out: dict[str, float] = {}
        for i, pair in enumerate(self.pairs):
            finite = int(np.isfinite(x[i]).sum())
            if finite >= MIN_FEATURE_SHARE * x.shape[1] and math.isfinite(float(p[i])):
                out[str(pair)] = float(p[i])
        return out

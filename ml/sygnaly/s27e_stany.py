"""S27e: etykiety stanu rynku z walk-forward (bez znajomości okresu testu).

Pomiar S27c liczył stany z parametrów produkcyjnych HMM (`agents/config/params.json`,
dopasowanie na całej historii do 2026-12-03), więc etykiety znały okres testu. Tu model HMM
dopasowujemy co 91 dni od 2021-01-01 tylko na obserwacjach sprzed początku okresu (ten sam kod
co agent Reżim: `regime_prototypes`, `fit_hmm`, `label_states`; 5 stanów, nasiona 0–2,
200 iteracji EM) i filtrujemy każdą dobę okresu na oknie 120 dób (co najmniej 30 obserwacji),
jak `RegimeAgent.evaluate`. Obserwacje: (ret_log_24h, ln vol_realized_24h) z `ryzyko.npz`.

Wyjście w formacie `stan.npz` z S27c (para → kolumny t, stan; −1 = brak), więc skrypty oceny
działają bez zmian.

    uv run python ml/sygnaly/s27e_stany.py <ryzyko.npz> <stan_wf.npz>
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "services/platform/src"))
from goatcash.agents._impl.agents import label_states  # noqa: E402
from goatcash.agents._impl.calibrate import regime_prototypes  # noqa: E402
from goatcash.agents._impl.hmm import fit_hmm, permute  # noqa: E402

DAY = 86_400_000
T2021 = 1_609_459_200_000
STEPS = 120
MIN_OBS = 30
N_STATES = 5


def grid(path: Path) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Doby × pary: surowe obserwacje (zwrot, ln zmienność), maska i czasy wierszy."""
    z = np.load(path)
    pairs = list(z.files)
    t_all = np.concatenate([z[p][:, 0] for p in pairs]).astype(np.int64)
    d0, d1 = int(t_all.min() // DAY), int(t_all.max() // DAY)
    n = d1 - d0 + 1
    raw = np.zeros((n, len(pairs), 2))
    mask = np.zeros((n, len(pairs)), dtype=bool)
    rows = np.full((n, len(pairs)), -1, dtype=np.int64)
    for j, p in enumerate(pairs):
        a = z[p]
        k = (a[:, 0].astype(np.int64) // DAY - d0).astype(int)
        ret, vol = a[:, 5], a[:, 6]
        ok = np.isfinite(ret) & np.isfinite(vol) & (vol > 0)
        raw[k[ok], j, 0] = ret[ok]
        raw[k[ok], j, 1] = np.log(vol[ok])
        mask[k[ok], j] = True
        rows[k, j] = a[:, 0].astype(np.int64)
    days = (np.arange(n) + d0) * DAY
    return pairs, days, raw, mask, rows


def main() -> None:
    pairs, days, raw, mask, rows = grid(Path(sys.argv[1]))
    states = np.full(mask.shape, -1)
    starts = list(range(T2021, int(days.max()) + DAY, 91 * DAY))
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else int(days.max()) + DAY
        known = days < start
        pts = raw[known][mask[known]]
        mean, scale = pts.mean(axis=0), pts.std(axis=0)
        obs = (raw - mean) / scale
        obs[~mask] = 0.0
        res = fit_hmm(
            obs[known],
            mask[known],
            N_STATES,
            seeds=(0, 1, 2),
            max_iter=200,
            init_means=regime_prototypes(obs[known][mask[known]]),
        )
        model = permute(res.model, label_states(res.model.means, res.model.covars))
        start_p = model.stationary()
        for k in np.flatnonzero((days >= start) & (days < end)):
            lo = max(0, k - STEPS + 1)
            alpha = model.filter_batch(obs[lo : k + 1], mask[lo : k + 1], start_p)[-1]
            ok = mask[k] & (mask[lo : k + 1].sum(axis=0) >= MIN_OBS)
            states[k, ok] = np.argmax(alpha[ok], axis=1)
        print(
            n,
            np.datetime64(start, "ms"),
            np.bincount(states[(days >= start) & (days < end)].ravel() + 1, minlength=6)[1:],
            flush=True,
        )
    out = {}
    for j, p in enumerate(pairs):
        have = rows[:, j] >= 0
        out[p] = np.column_stack([rows[have, j], states[have, j]])
    np.savez(sys.argv[2], **out)


if __name__ == "__main__":
    main()

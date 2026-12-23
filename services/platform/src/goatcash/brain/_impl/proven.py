"""Rodziny z dowodem przewagi: tylko one mogą dostać klasę A albo B (ADR-0014, D1).

Krok M4 powstaje przed bramką G20c, więc kolejność bramek nie chroni już sama przed kartą A/B
bez dowodu. Chroni ta lista: rodzina trafia na nią dopiero po części ekonomicznej G20c
(zamrożony okres, `docs/gates/G20c.passed.json`). Pusta lista = każda decyzja to Obserwacja.
"""

PROVEN_FAMILIES: frozenset[str] = frozenset()

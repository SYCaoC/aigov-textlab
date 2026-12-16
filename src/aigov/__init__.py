"""aigov-textlab: text-as-data tools for global AI governance research.

Core measures
-------------
- SMCI (Sovereignty Model Congruence Index): dictionary-based congruence of
  participants' pre-negotiation positions (``aigov.smci``).
- Rule legalization index: manual OPD coding support with reliability
  statistics (``aigov.opd``).
- Hedging and deontic modality: automatic proxies for obligation strength
  and strategic ambiguity (``aigov.hedging``).
- Draft softening: clause alignment across negotiation drafts
  (``aigov.drafts``).
"""

__version__ = "1.0.0"

from .io import Document, load_corpus, load_document  # noqa: E402,F401
from .lexicon import Lexicon  # noqa: E402,F401

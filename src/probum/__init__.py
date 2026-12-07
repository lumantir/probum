"""Probum: a verifiable receipt for every AI answer used in a decision.

    import probum
    from anthropic import Anthropic

    client = probum.wrap(Anthropic(), approved_by="ana@example.org", policy="credit-policy-v3")

Each ``messages.create`` (Anthropic) or ``chat.completions.create`` / ``responses.create``
(OpenAI) call through ``client`` now leaves a signed receipt in a local, append-only
chain. The receipt holds hashes, never content; exact copies of what was hashed stay
in the local store (``keep_evidence=False`` turns that off). ``probum verify`` checks it.
"""

# The project's name lives here and nowhere else in the code.
NAME = "probum"
FORMAT = f"{NAME}/0.1"
DEFAULT_DIR = f".{NAME}"
ENV_HOME = f"{NAME.upper()}_HOME"
ENV_PASSPHRASE = f"{NAME.upper()}_KEY_PASSPHRASE"

__version__ = "0.1.0"

from .receipt import Openings, build_receipt, digest, receipt_id  # noqa: E402
from .store import Store, open_store  # noqa: E402
from .verify import Report, verify_chain, verify_receipt  # noqa: E402
from .wrap import SealError, wrap  # noqa: E402

__all__ = [
    "NAME",
    "FORMAT",
    "Openings",
    "Report",
    "SealError",
    "Store",
    "build_receipt",
    "digest",
    "open_store",
    "receipt_id",
    "verify_chain",
    "verify_receipt",
    "wrap",
]

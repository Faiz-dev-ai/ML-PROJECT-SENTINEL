"""Seeded failure streams. Keep the legacy draw order for the interactive factory."""

from hashlib import sha256
import json
from random import Random
from typing import Literal

RNGStrategy = Literal["legacy-v1", "split-v1"]
Mechanism = Literal["initial_tool", "replacement_tool", "twf_decision", "rnf_cycle"]


def derive_seed(seed: int, machine_id: str, mechanism: Mechanism) -> int:
    """Split-v1 seed: big-endian integer from SHA-256 of a canonical JSON tuple."""
    material = json.dumps(
        ("sentinel-rng/split-v1", seed, machine_id, mechanism),
        ensure_ascii=True, separators=(",", ":"),
    ).encode("ascii")
    return int.from_bytes(sha256(material).digest(), "big")


class FaultRandomStreams:
    def __init__(self, seed: int, machine_id: str, strategy: RNGStrategy):
        if strategy == "legacy-v1":
            shared = Random(seed)
            self.initial_tool = self.replacement_tool = self.twf_decision = self.rnf_cycle = shared
        elif strategy == "split-v1":
            self.initial_tool = Random(derive_seed(seed, machine_id, "initial_tool"))
            self.replacement_tool = Random(derive_seed(seed, machine_id, "replacement_tool"))
            self.twf_decision = Random(derive_seed(seed, machine_id, "twf_decision"))
            self.rnf_cycle = Random(derive_seed(seed, machine_id, "rnf_cycle"))
        else:
            raise ValueError("Unsupported RNG strategy")

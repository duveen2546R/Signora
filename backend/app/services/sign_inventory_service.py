"""Declared vocabulary for text planning. A manifest is not a playable motion library."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

INVENTORY_PATH = Path(__file__).resolve().parents[2] / "resources" / "sign_inventory.txt"


@dataclass(frozen=True)
class SignInventory:
    filenames: dict[str, str]
    version: str

    @classmethod
    def read(cls, path: Path = INVENTORY_PATH) -> "SignInventory":
        payload = path.read_bytes()
        entries: dict[str, str] = {}
        for line in payload.decode("utf-8-sig").splitlines():
            if not line.strip():
                continue
            match = re.fullmatch(r"([A-Z0-9_]+)\s+-\s+([a-z0-9_]+\.fbx)", line.strip())
            if not match or match[1] in entries:
                raise ValueError(f"Invalid or duplicate inventory entry: {line}")
            entries[match[1]] = match[2]
        if not entries:
            raise ValueError("The sign inventory is empty.")
        # Hash the meaning-bearing mapping, independent of CRLF versus LF.
        version = hashlib.sha256(repr(sorted(entries.items())).encode()).hexdigest()
        return cls(entries, version)

    def catalog(self) -> list[dict]:
        """The whole library. It is small enough to send in full, and only the full list lets
        the planner choose a same-meaning sign (e.g. OTHER for 'the rest') instead of spelling."""
        return self.candidates("", limit=len(self.filenames))

    def candidates(self, text: str, limit: int = 80) -> list[dict]:
        """Bound prompt size; retrieval never decides synonym equivalence."""
        words = set(re.findall(r"[a-z]+", text.lower().replace("’", "'")))
        lemmas = words | {w[:-1] for w in words if w.endswith("s")}
        number_names = "zero one two three four five six seven eight nine ten".split()
        lemmas.update(str(value) for value, name in enumerate(number_names) if name in words)
        common = {"ME", "YOU", "HE", "SHE", "WE", "THEY", "NOT", "TRUE", "PERSON",
                  "MEAN", "EXPLAIN", "WORD", "SENTENCE", "PLURAL", "SINGULAR", "EXAMPLE", "ENGLISH"}
        def score(name: str) -> tuple:
            parts = set(name.lower().split("_"))
            parts.update(word[:-1] for word in tuple(parts) if word.endswith("s"))
            return (-len(parts & lemmas), -(name in common), name)
        ranked = sorted(self.filenames, key=score)
        # Always provide letters for literal forms; their identity still needs review.
        letters = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c in self.filenames]
        selected = letters + [g for g in ranked if g not in letters][:max(0, limit - len(letters))]
        return [{"gloss": g, "filename": self.filenames[g],
                 "meaningUnverified": True,
                 "ambiguous": len(g) == 1 or g in {"AM", "I_M", "HE_S", "SHE_S", "THEY_RE", "YOU_RE", "DONT"}}
                for g in selected]

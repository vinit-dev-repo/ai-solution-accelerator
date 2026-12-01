"""Loading of YAML/JSON documents and of the solution manifest (C02-01)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from accel_contract_tools.registry import ContractToolError, load_document
from accel_contracts import validate

from .errors import ConfigError, Problem

SOLUTION_SCHEMA = "solution-manifest"


def read_document(path: Path | str) -> Any:
    """Parse a ``.json`` / ``.yaml`` / ``.yml`` file; raise ``ConfigError`` if it cannot be read."""
    path = Path(path)
    try:
        return load_document(path)
    except ContractToolError as exc:
        text = str(exc)
        prefix = f"{path}: "
        message = text[len(prefix):] if text.startswith(prefix) else text
        raise ConfigError("cannot load document",
                          [Problem("unreadable", message, file=path.as_posix())]) from exc


def pointer_to_key(pointer: str) -> str:
    """``/modules/0/version`` -> ``modules[0].version``."""
    out = ""
    for part in pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        out += f"[{part}]" if part.isdigit() else (f".{part}" if out else part)
    return out


def path_to_key(path: tuple[str | int, ...]) -> str:
    """Dotted key for a tuple path, for messages: ``("K01", "retry", 0)`` -> ``K01.retry[0]``."""
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


@dataclass(frozen=True)
class SolutionEntry:
    """One element of ``modules`` in the solution manifest."""

    module_id: str
    version: str
    provider: str | None
    capabilities: tuple[str, ...]  # provider capability flags this solution needs
    index: int


@dataclass(frozen=True)
class Solution:
    """A validated solution manifest. ``data`` is the parsed document; treat it as read-only."""

    path: Path
    data: Mapping[str, Any]
    entries: tuple[SolutionEntry, ...]

    @property
    def file(self) -> str:
        """Path of the manifest file, with forward slashes; used in problem messages."""
        return self.path.as_posix()

    @property
    def id(self) -> str:
        """Solution id from the manifest."""
        return self.data["id"]

    @property
    def version(self) -> str:
        """Solution version from the manifest."""
        return self.data["version"]

    @property
    def environment(self) -> str:
        """Environment name from the manifest (for example ``dev``)."""
        return self.data["environment"]

    @property
    def policies(self) -> Mapping[str, Any]:
        """The ``policies`` block of the manifest."""
        return self.data["policies"]

    @property
    def credentials(self) -> Mapping[str, str]:
        """The ``credentials`` block: name to ``secret://`` reference."""
        return self.data["credentials"]

    def entry(self, module_id: str) -> SolutionEntry | None:
        """The ``modules`` entry for a module id, or None when the solution does not list it."""
        return next((e for e in self.entries if e.module_id == module_id), None)


def load_solution(path: Path | str) -> Solution:
    """Load a solution manifest and validate it against the C01 schema.

    Raises ``ConfigError`` listing every problem. A credential that is not a
    ``secret://`` reference is reported as ``plaintext_credential``.
    """
    path = Path(path)
    data = read_document(path)
    file = path.as_posix()
    problems: list[Problem] = []
    for issue in validate(SOLUTION_SCHEMA, data):
        if issue.path.startswith("/credentials/"):
            problems.append(Problem(
                "plaintext_credential",
                "a credential must be a secret:// reference, never a literal value",
                file=file, key=pointer_to_key(issue.path)))
        else:
            problems.append(Problem("schema_invalid", issue.message, file=file,
                                    key=pointer_to_key(issue.path) or None))
    entries: list[SolutionEntry] = []
    if not problems:
        for index, raw in enumerate(data["modules"]):
            wanted = raw.get("capabilities", [])
            if not isinstance(wanted, list) or not all(isinstance(c, str) and c for c in wanted):
                problems.append(Problem(
                    "schema_invalid", "must be a list of capability flag names",
                    file=file, key=f"modules[{index}].capabilities"))
                wanted = []
            entries.append(SolutionEntry(raw["id"], raw["version"], raw.get("provider"),
                                         tuple(wanted), index))
    if problems:
        raise ConfigError(f"solution manifest {file} is invalid", problems)
    return Solution(path, data, tuple(entries))

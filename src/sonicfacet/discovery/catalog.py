"""Local candidate catalog JSON loader with bounded input and value-free errors."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError as PydanticValidationError

from sonicfacet.domain.discovery import CandidateCatalog
from sonicfacet.errors import SourceFormatError

MAX_CATALOG_BYTES = 64 * 1024 * 1024


def _summarize_validation_error(exc: PydanticValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "catalog"
        parts.append(f"{location}: {error['type']}")
    return "; ".join(parts)


def load_catalog_file(path: Path, *, max_bytes: int = MAX_CATALOG_BYTES) -> CandidateCatalog:
    """Load and validate a candidate catalog JSON file.

    Messages never include raw candidate values or personal data; only error
    types and structural locations are reported.
    """
    path = Path(path)
    try:
        size = path.stat().st_size
        if size > max_bytes:
            raise SourceFormatError("catalog file exceeds the maximum supported size")
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SourceFormatError(f"cannot read catalog file: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise SourceFormatError(f"catalog file is not valid UTF-8: {exc}") from exc

    try:
        raw = json.loads(content)
    except json.JSONDecodeError as exc:
        raise SourceFormatError(f"catalog file is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise SourceFormatError("catalog root must be an object")
    if raw.get("schema_version") != 1:
        raise SourceFormatError("unsupported catalog schema_version")

    payload = dict(raw)
    payload["schema_version"] = "1"
    try:
        return CandidateCatalog.model_validate(payload)
    except PydanticValidationError as exc:
        raise SourceFormatError(f"invalid catalog: {_summarize_validation_error(exc)}") from exc

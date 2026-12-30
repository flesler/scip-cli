"""Synthesize SCIP Import (role=2) mentions from TypeScript/JavaScript import syntax.

scip-typescript often records only Definition/Reference roles. unused_imports and
single_use_imports expect Import (role=2) bindings per the SCIP spec.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

_TS_JS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")

_DEFAULT_IMPORT = re.compile(
    r"""^\s*import\s+(?P<type>type\s+)?(?P<name>[\w$]+)\s+from\s+['"](?P<spec>[^'"]+)['"]\s*;?\s*$"""
)
_NAMESPACE_IMPORT = re.compile(
    r"""^\s*import\s+\*\s+as\s+(?P<name>[\w$]+)\s+from\s+['"](?P<spec>[^'"]+)['"]\s*;?\s*$"""
)
_NAMED_IMPORT = re.compile(
    r"""^\s*import\s+(?P<type>type\s+)?\{(?P<names>[^}]+)\}\s+from\s+['"](?P<spec>[^'"]+)['"]\s*;?\s*$"""
)
_SIDE_EFFECT = re.compile(r"""^\s*import\s+['"][^'"]+['"]\s*;?\s*$""")
_BINDING = re.compile(r"(?P<type>type\s+)?(?P<exported>[\w$]+)(?:\s+as\s+(?P<local>[\w$]+))?")
_NON_CODE = re.compile(r"""//[^\n]*|/\*.*?\*/|'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""", re.S)


@dataclass(frozen=True)
class _Import:
    line: int
    spec: str
    exported: str
    local: str
    type_only: bool = False
    namespace: bool = False


def _posix_norm(path: str) -> str:
    parts: list[str] = []
    for segment in path.split("/"):
        if segment == "..":
            if parts:
                parts.pop()
        elif segment and segment != ".":
            parts.append(segment)
    return "/".join(parts)


def _resolve_spec(importer_path: str, spec: str, known_paths: set[str]) -> str | None:
    if not spec.startswith("."):
        return None
    raw = spec.split("?", 1)[0]
    joined = _posix_norm(f"{PurePosixPath(importer_path).parent.as_posix()}/{raw}")
    candidates: list[str] = []
    s = joined
    candidates.append(s)
    if not any(s.endswith(ext) for ext in _TS_JS_SUFFIXES):
        for ext in _TS_JS_SUFFIXES:
            candidates.append(s + ext)
        for ext in (".ts", ".tsx", ".mts"):
            candidates.append(str(PurePosixPath(s) / ("index" + ext)))
    for path in candidates:
        if path in known_paths:
            return path
        norm = path.lstrip("./")
        if norm in known_paths:
            return norm
    return None


def _chunk_for_line(conn: sqlite3.Connection, doc_id: int, line: int) -> int | None:
    row = conn.execute(
        """
        SELECT id FROM chunks
        WHERE document_id = ? AND start_line <= ? AND end_line >= ?
        ORDER BY start_line
        LIMIT 1
        """,
        (doc_id, line, line),
    ).fetchone()
    if row:
        return row[0]
    row = conn.execute(
        "SELECT id FROM chunks WHERE document_id = ? ORDER BY start_line LIMIT 1",
        (doc_id,),
    ).fetchone()
    return row[0] if row else None


def _symbol_ids_for_binding(
    conn: sqlite3.Connection,
    def_path: str,
    binding: str,
    *,
    namespace: bool = False,
) -> list[int]:
    file_label = PurePosixPath(def_path).name
    if namespace:
        row = conn.execute(
            """
            SELECT gs.id
            FROM global_symbols gs
            JOIN defn_enclosing_ranges der ON der.symbol_id = gs.id
            JOIN documents d ON der.document_id = d.id
            WHERE d.relative_path = :path
              AND (substr(gs.symbol, -length(:plain)) = :plain OR substr(gs.symbol, -length(:quoted)) = :quoted)
            LIMIT 1
            """,
            {"path": def_path, "plain": f"/{file_label}/", "quoted": f"`{file_label}`/"},
        ).fetchone()
        return [row[0]] if row else []

    stem = f"`{file_label}`/{binding}"
    rows = conn.execute(
        """
        SELECT gs.id
        FROM global_symbols gs
        JOIN defn_enclosing_ranges der ON der.symbol_id = gs.id
        JOIN documents d ON der.document_id = d.id
        WHERE d.relative_path = :path
          AND (
              gs.display_name = :binding
              OR substr(gs.symbol, -length(:fn)) = :fn
              OR substr(gs.symbol, -length(:type)) = :type
          )
        """,
        {"path": def_path, "binding": binding, "fn": stem + "().", "type": stem + "#"},
    ).fetchall()
    return [row[0] for row in rows]


def _parse_import_lines(source: str) -> list[_Import]:
    bindings: list[_Import] = []
    for index, line in enumerate(source.splitlines()):
        if _SIDE_EFFECT.match(line):
            continue
        m = _NAMESPACE_IMPORT.match(line)
        if m:
            bindings.append(_Import(index, m["spec"], "*", m["name"], namespace=True))
            continue
        m = _DEFAULT_IMPORT.match(line)
        if m:
            bindings.append(_Import(index, m["spec"], "default", m["name"], bool(m["type"])))
            continue
        m = _NAMED_IMPORT.match(line)
        if m:
            for part in m["names"].split(","):
                if binding := _BINDING.fullmatch(part.strip()):
                    name = binding["exported"]
                    bindings.append(
                        _Import(index, m["spec"], name, binding["local"] or name, bool(m["type"] or binding["type"]))
                    )
    return bindings


def synthesize_import_mentions(conn: sqlite3.Connection, project_root: Path) -> int:
    """Insert role=2 rows for local import bindings. Returns rows inserted."""
    project_root = project_root.resolve()
    doc_rows = conn.execute("SELECT id, relative_path FROM documents").fetchall()
    known_paths = {row[1] for row in doc_rows}
    inserted = 0
    for doc_id, rel_path in doc_rows:
        if not rel_path.endswith(_TS_JS_SUFFIXES):
            continue
        source_path = project_root / rel_path
        if not source_path.is_file():
            continue
        try:
            source = source_path.read_text(encoding="utf-8")
        except OSError:
            continue
        chunk_cache: dict[int, int | None] = {}
        imports = _parse_import_lines(source)
        identifiers: set[str] | None = None
        for binding in imports:
            def_path = _resolve_spec(rel_path, binding.spec, known_paths)
            if not def_path:
                continue
            sym_ids = _symbol_ids_for_binding(conn, def_path, binding.exported, namespace=binding.namespace)
            if not sym_ids:
                continue
            if binding.type_only and identifiers is None:
                lines = source.splitlines()
                for imp in imports:
                    lines[imp.line] = ""
                identifiers = set(re.findall(r"[\w$]+", _NON_CODE.sub(" ", "\n".join(lines))))
            line_no = binding.line
            if line_no not in chunk_cache:
                chunk_cache[line_no] = _chunk_for_line(conn, doc_id, line_no)
            chunk_id = chunk_cache[line_no]
            if chunk_id is None:
                continue
            for sym_id in sym_ids:
                # A missing annotation reference would turn a synthetic import into a false unused finding.
                if (
                    binding.type_only
                    and identifiers
                    and binding.local in identifiers
                    and not conn.execute(
                        """SELECT 1 FROM mentions m JOIN chunks c ON c.id = m.chunk_id
                           WHERE c.document_id = ? AND m.symbol_id = ? AND m.role NOT IN (1, 2) LIMIT 1""",
                        (doc_id, sym_id),
                    ).fetchone()
                ):
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO mentions (chunk_id, symbol_id, role) VALUES (?, ?, 2)",
                    (chunk_id, sym_id),
                )
                inserted += cur.rowcount
    return inserted

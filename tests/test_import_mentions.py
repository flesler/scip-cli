"""Import mention synthesis (role=2) for import analyze checks on scip-typescript indexes."""

from __future__ import annotations

from scip_cli.analyze import file as file_checks
from scip_cli.indexing.import_mentions import synthesize_import_mentions

from .analyze_db import AnalyzeDbBuilder
from .fixture_catalog import USER_FILE


def test_synthesize_enables_unused_and_single_use_imports(tmp_path):
    (tmp_path / "src/lib").mkdir(parents=True)
    (tmp_path / "src/lib/once.ts").write_text("export function onceFn() {}\n", encoding="utf-8")
    (tmp_path / USER_FILE).write_text(
        "import { onceFn } from './lib/once.ts';\nexport function run() { onceFn(); }\n",
        encoding="utf-8",
    )
    b = AnalyzeDbBuilder()
    once = b.define("src/lib/once.ts", "onceFn")
    b.define(USER_FILE, "run")
    b.reference(USER_FILE, once)
    conn = b.finish()
    synthesize_import_mentions(conn, tmp_path)
    conn.commit()
    assert any("onceFn" in line for line in file_checks.single_use_imports(conn, USER_FILE, limit=10))


def test_only_exact_exported_names_get_import_mentions(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / USER_FILE).write_text(
        "import { MISSING, send, re_d, receive as handle } from './source';\n",
        encoding="utf-8",
    )
    b = AnalyzeDbBuilder()
    b.add_file(USER_FILE)
    for name in ("first", "Send", "read", "handle", "receive"):
        b.define("src/source.ts", name)
    conn = b.finish()
    assert synthesize_import_mentions(conn, tmp_path) == 1
    assert file_checks.unused_imports(conn, USER_FILE) == ["receive"]


def test_type_uses_without_scip_references_match_local_identifiers(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / USER_FILE).write_text(
        "import type { Message, Receipt as Ticket } from './source';\n"
        "import { type Payload as Body, type Extra } from './source';\n"
        "// Ticket and Extra are not used\n"
        "export function render(m: Message, body: Body, extra: string, TicketId: number) { return 'Ticket'; }\n",
        encoding="utf-8",
    )
    b = AnalyzeDbBuilder()
    b.add_file(USER_FILE)
    for name in ("Message", "Receipt", "Payload", "Extra"):
        b.define_type("src/source.ts", name)
    conn = b.finish()
    synthesize_import_mentions(conn, tmp_path)
    assert file_checks.unused_imports(conn, USER_FILE) == ["Extra", "Receipt"]

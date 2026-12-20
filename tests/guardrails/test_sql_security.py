"""Guardrail: the database stays locked down. RLS everywhere, `payments` private, no API writes."""
from __future__ import annotations

import re

import pytest

from tests.guardrails.repo_files import ROOT, read

pytestmark = pytest.mark.guardrail

RESULT_TABLES = ("stores", "store_kpis", "store_hourly", "store_daily", "store_peer", "store_outlook", "insights")


def strip_comments(text: str) -> str:
    """A commented-out `revoke` or `enable row level security` must not satisfy a check."""
    return re.sub(r"--[^\n]*", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S))


def all_sql() -> str:
    return "\n".join(strip_comments(read(p)).lower() for p in sorted((ROOT / "db").glob("*.sql")))


def test_every_table_has_row_level_security() -> None:
    sql = all_sql()
    tables = re.findall(r"create table (?:if not exists )?(?:public\.)?(\w+)", sql)
    assert tables, "no tables found in db/*.sql"
    missing = [t for t in tables
               if not re.search(rf"alter table (?:public\.)?{t}\s+enable row level security", sql)]
    assert not missing, f"tables without row level security: {missing}"


def test_api_roles_get_no_write_policies() -> None:
    offenders = re.findall(r"create policy[^;]*?\bfor\s+(insert|update|delete|all)\b", all_sql())
    assert not offenders, f"write policy for API roles: {offenders}"


def test_payments_table_is_private() -> None:
    sql = all_sql()
    assert re.search(r"create table (?:if not exists )?(?:public\.)?payments\b", sql), "payments table not defined"
    assert not re.search(r"create policy[^;]*?\bon\s+(?:public\.)?payments\b", sql), "payments must have no policy"
    assert re.search(r"revoke all on (?:table )?(?:public\.)?payments from anon, authenticated", sql)


def test_realtime_publication_covers_results_but_not_payments() -> None:
    sql = all_sql()
    statements = re.findall(r"alter publication supabase_realtime add table ([^;]+);", sql)
    published = {name.strip().replace("public.", "") for stmt in statements for name in stmt.split(",")}
    assert set(RESULT_TABLES) <= published, f"not published: {set(RESULT_TABLES) - published}"
    assert "payments" not in published


PRIVATE_TABLES = ("payments", "planted_events")


def test_comments_do_not_count_as_protection() -> None:
    assert "revoke" not in strip_comments("-- revoke all on payments from anon;\n/* revoke */")


def test_nothing_is_ever_granted_on_a_private_table_to_an_api_role() -> None:
    sql = all_sql()
    offenders = [m for t in PRIVATE_TABLES
                 for m in re.findall(rf"grant\b[^;]*\bon\s+(?:table\s+)?(?:public\.)?\"?{t}\"?[^;]*", sql)
                 if not m.startswith("revoke")]
    assert not offenders, f"grant on a private table: {offenders}"


def test_row_level_security_is_never_switched_off() -> None:
    assert not re.search(r"(?:disable|no force)\s+row level security", all_sql())


def test_quoted_or_dynamic_policies_on_private_tables_are_not_hiding() -> None:
    sql = all_sql()
    assert not re.search(r"create policy[^;]*\bon\s+(?:public\.)?\"?(?:payments|planted_events)\"?", sql)
    for block in re.findall(r"do \$\$.*?end \$\$", sql, flags=re.S):
        if "execute" in block:   # dynamic DDL is allowed only if it never touches a private table
            assert not any(name in block for name in PRIVATE_TABLES), f"dynamic DDL touches a private table: {block}"


def test_the_publication_is_never_widened_beyond_named_tables() -> None:
    sql = all_sql()
    assert not re.search(r"publication[^;]*\b(?:for all tables|tables in schema)\b", sql)
    assert not re.search(r"alter publication\s+\w+\s+set\b", sql)


@pytest.mark.parametrize("table", PRIVATE_TABLES)
def test_private_tables_are_revoked_from_the_api_roles(table: str) -> None:
    assert re.search(rf"revoke all on (?:table )?(?:public\.)?{table} from anon, authenticated", all_sql())


def test_payments_is_defensively_removed_from_the_publication_and_its_sequence_is_locked() -> None:
    sql = all_sql()
    assert re.search(r"alter publication supabase_realtime drop table (?:public\.)?payments", sql)
    assert re.search(r"revoke all on sequence (?:public\.)?payments_txn_id_seq from anon, authenticated", sql)

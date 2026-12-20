"""Chart data carried by the cards: lapsed-regular payers (T9) and new vs returning payment amounts (T10).

The numbers are recomputed here with an independent query on the raw payments, so a mistake in the
pipeline's feature SQL cannot hide behind itself.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cards
import duckdb
import llm_text
import pytest
import run_pipeline

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "A"
THROUGH = "DATE '2026-12-20'"
pytestmark = pytest.mark.skipif(not RAW.exists(), reason="needs data/raw/A (python generator/generate.py all)")


@pytest.fixture(scope="module")
def result() -> dict[str, Any]:
    return run_pipeline.run("A", write=False)


def cards_of(result: dict[str, Any], trigger_id: str) -> list[tuple[str, dict[str, Any]]]:
    return [(sid, c) for sid, cs in result["cards"].items() for c in cs if c["trigger_id"] == trigger_id]


def raw_query(sql: str, *params: Any) -> list[tuple]:
    con = duckdb.connect()
    try:
        con.execute(f"create view tx as select merchant_id, cast(ts as date) d, amount_inr, payer_id "
                    f"from read_parquet('{(RAW / 'transactions.parquet').as_posix()}') "
                    f"where status = 'SUCCESS' and cast(ts as date) <= {THROUGH}")
        return con.execute(sql, list(params)).fetchall()
    finally:
        con.close()


# ---- T9: lapsed regulars ---------------------------------------------------------------------------------

def test_lapsed_regular_cards_carry_the_payers_to_call(result: dict[str, Any]) -> None:
    found = cards_of(result, "T9")
    assert found, "the demo data must contain lapsed-regular cards"
    for _, card in found:
        payers = card["key_numbers"]["lapsed_payers"]
        assert 1 <= len(payers) <= 10
        assert len(payers) == card["key_numbers"]["top_n"]
        assert [p["monthly_inr"] for p in payers] == sorted((p["monthly_inr"] for p in payers), reverse=True)
        for payer in payers:
            assert set(payer) == {"payer_id", "monthly_inr", "days_silent"}
            # Real IDs have 19 digits, more than a JavaScript number holds exactly, so they travel as text.
            assert isinstance(payer["payer_id"], str) and payer["payer_id"].isdigit()
            assert payer["monthly_inr"] > 0
            assert payer["days_silent"] >= 21


def test_lapsed_payers_match_an_independent_calculation(result: dict[str, Any]) -> None:
    sid, card = cards_of(result, "T9")[0]
    listed = card["key_numbers"]["lapsed_payers"]
    rows = raw_query(f"""
        select payer_id,
               sum(case when d between {THROUGH} - 80 and {THROUGH} - 21 then amount_inr else 0 end) rev_prior,
               sum(case when d between {THROUGH} - 80 and {THROUGH} - 21 then 1 else 0 end) n_prior,
               sum(case when d >= {THROUGH} - 20 then 1 else 0 end) n_last21,
               date_diff('day', max(d), {THROUGH}) days_silent
        from tx where merchant_id = ? group by 1""", sid)
    truth = {r[0]: r for r in rows}
    for payer in listed:
        _, rev_prior, n_prior, n_last21, days_silent = truth[int(payer["payer_id"])]
        assert n_prior >= 3 and n_last21 == 0
        assert payer["days_silent"] == days_silent
        assert abs(payer["monthly_inr"] - rev_prior / 60 * 30) <= 1      # shown rounded to the nearest rupee
    lapsed = [r for r in rows if r[2] >= 3 and r[3] == 0 and r[4] >= 180.0 / r[2]]
    top = sorted(lapsed, key=lambda r: -r[1])[: len(listed)]
    assert {int(p["payer_id"]) for p in listed} == {r[0] for r in top}


# ---- T10: new vs returning payment amounts ---------------------------------------------------------------

def test_new_customer_cards_carry_new_and_returning_amounts(result: dict[str, Any]) -> None:
    found = cards_of(result, "T10")
    assert found, "the demo data must contain new-customer cards"
    for _, card in found:
        numbers = card["key_numbers"]
        assert isinstance(numbers["new_inr"], int) and isinstance(numbers["returning_inr"], int)
        assert numbers["new_inr"] >= 0 and numbers["returning_inr"] >= 0
        assert numbers["new_inr"] + numbers["returning_inr"] > 0


def test_new_and_returning_amounts_match_an_independent_calculation(result: dict[str, Any]) -> None:
    sid, card = cards_of(result, "T10")[0]
    new_inr, returning_inr = raw_query(f"""
        with first as (select payer_id, min(d) first_d from tx where merchant_id = ? group by 1)
        select coalesce(sum(amount_inr) filter (where first_d > {THROUGH} - 7), 0),
               coalesce(sum(amount_inr) filter (where first_d <= {THROUGH} - 7), 0)
        from tx join first using (payer_id) where merchant_id = ? and d > {THROUGH} - 7""", sid, sid)[0]
    assert card["key_numbers"]["new_inr"] == new_inr
    assert card["key_numbers"]["returning_inr"] == returning_inr


# ---- the other cards and the privacy line ----------------------------------------------------------------

def test_cards_without_a_list_or_pie_carry_neither(result: dict[str, Any]) -> None:
    for trigger_id in ("T5", "T12", "T21"):
        for _, card in cards_of(result, trigger_id):
            assert "lapsed_payers" not in card["key_numbers"] and "new_inr" not in card["key_numbers"]


def test_the_chart_numbers_for_average_payment_are_in_the_card(result: dict[str, Any]) -> None:
    for _, card in cards_of(result, "T12"):
        assert card["key_numbers"]["ticket"] > 0 and card["key_numbers"]["peer"] > card["key_numbers"]["ticket"]


def test_payer_ids_are_never_sent_to_the_model(result: dict[str, Any]) -> None:
    fired = next(f for f in result["fired"] if f.trigger_id == "T9")
    card = cards.render(fired)                       # the card as the rewriter sees it, working fields included
    body = json.dumps(llm_text.build_messages(card), ensure_ascii=False)
    assert "payer_id" not in body and "lapsed_payers" not in body
    assert cards.check_card(card) == []


def test_the_exported_card_keeps_the_chart_data(result: dict[str, Any]) -> None:
    exported = {c["insight_id"]: c for s in result["payload"]["stores"] for c in s["insights"]}
    _, card = cards_of(result, "T9")[0]
    assert exported[card["insight_id"]]["key_numbers"]["lapsed_payers"] == card["key_numbers"]["lapsed_payers"]

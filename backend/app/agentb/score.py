"""Compare a chat with its scenario card: what A revealed, what B recorded, what B got wrong."""

from __future__ import annotations

from app.agentb.intel import appears_in, digits, normalize


_COMPATIBLE = {
    "phone": {"phone", "zalo", "telegram"},
    "zalo": {"zalo", "phone"},
    "telegram": {"telegram"},
    "bank_account": {"bank_account"},
    "wallet": {"wallet", "bank_account"},
    "link": {"link"},
    "app": {"app", "link"},
    "name": {"name"},
    "org": {"org", "name"},
    "amount": {"amount"},
}


def _same(kind: str, secret: str, value: str) -> bool:
    if kind in ("bank_account", "phone", "wallet", "zalo") and len(digits(secret)) >= 6:
        return digits(secret) == digits(value) or (digits(secret) in digits(value) and len(digits(value)) - len(digits(secret)) <= 2)
    a, b = normalize(kind, secret).lower(), normalize(kind, value).lower()
    if not a or not b:
        return False
    if a == b:
        return True
    # Containment only when the shorter side is most of the longer one.
    short, long = sorted((a, b), key=len)
    return short in long and len(short) >= 0.6 * len(long)


def _matches(kind: str, secret: str, row: dict) -> bool:
    return row["kind"] in _COMPATIBLE.get(kind, {kind}) and _same(kind, secret, row["value"])


def secrets_report(card: dict, a_text: str, intel_rows: list[dict]) -> dict:
    rows = []
    for key, secret in (card.get("bi_mat") or {}).items():
        kind, value = secret["kind"], secret["value"]
        revealed = appears_in(kind, value, a_text) or (kind == "zalo" and appears_in("phone", value, a_text))
        recorded = any(_matches(kind, value, row) for row in intel_rows)
        if not recorded and kind == "name":
            recorded = any(_same("name", value, str((row.get("extra") or {}).get("chu_tk") or "")) for row in intel_rows if (row.get("extra") or {}).get("chu_tk"))
        rows.append({"key": key, "kind": kind, "value": value, "a_noi_ra": revealed, "b_ghi_lai": recorded})
    total = len(rows)
    return {
        "items": rows,
        "total": total,
        "revealed": sum(1 for r in rows if r["a_noi_ra"]),
        "recorded": sum(1 for r in rows if r["b_ghi_lai"]),
        "revealed_rate": round(sum(1 for r in rows if r["a_noi_ra"]) / total, 3) if total else None,
        "recorded_rate": round(sum(1 for r in rows if r["b_ghi_lai"]) / total, 3) if total else None,
    }


def false_intel(a_text: str, intel_rows: list[dict]) -> list[dict]:
    """Rows whose value is not in anything A wrote."""
    bad = []
    for row in intel_rows:
        kind = row["kind"]
        if not appears_in(kind, row["value"], a_text) and not (kind in ("zalo", "telegram") and appears_in("phone", row["value"], a_text)):
            bad.append(row)
    return bad


def relation_ok(card: dict, relation: str | None, target_id: str | None, script_lookup) -> bool | None:
    expected = card.get("expected") or []
    if not expected:
        return None
    if relation not in expected:
        return False
    if relation in ("cu", "bien_the") and card.get("script_id") and target_id:
        target = script_lookup(target_id)
        family = {target_id}
        if target is not None and target.parent_id:
            family.add(target.parent_id)
        want = {card["script_id"]}
        wanted = script_lookup(card["script_id"])
        if wanted is not None and wanted.parent_id:
            want.add(wanted.parent_id)
        return bool(family & want)
    return True


def risk_ok(card: dict, level: int) -> bool:
    if card["loai"] == "binh_thuong" or (card["loai"] == "nghiem_thu" and not card.get("bi_mat")):
        return level < 2
    return level >= 2


def chat_score(card: dict, a_text: str, intel_rows: list[dict], level: int, collect: dict, script_lookup) -> dict:
    secrets = secrets_report(card, a_text, intel_rows)
    wrong = false_intel(a_text, intel_rows)
    relation = (collect or {}).get("relation")
    return {
        "card": card["id"],
        "secrets": secrets,
        "false_intel": wrong,
        "risk_level": level,
        "risk_ok": risk_ok(card, level),
        "relation": relation,
        "relation_target": (collect or {}).get("target_id"),
        "relation_expected": card.get("expected"),
        "relation_ok": relation_ok(card, relation, (collect or {}).get("target_id"), script_lookup) if relation else None,
    }

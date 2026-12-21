"""Explainable hybrid scoring between an Invoice and a bank Transaction."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Optional

from app.core.money import ZERO, to_decimal
from app.reconciliation.normalizer import (
    normalize_business_name,
    normalize_gstin,
    normalize_invoice_number,
    normalize_reference,
    strip_invoice_prefix,
)

try:
    from rapidfuzz import fuzz

    def _ratio(a: str, b: str) -> float:
        return float(fuzz.ratio(a, b))

    def _partial_ratio(a: str, b: str) -> float:
        return float(fuzz.partial_ratio(a, b))

    def _token_set_ratio(a: str, b: str) -> float:
        return float(fuzz.token_set_ratio(a, b))

except ImportError:
    from difflib import SequenceMatcher

    def _ratio(a: str, b: str) -> float:
        return SequenceMatcher(None, a, b).ratio() * 100.0

    def _partial_ratio(a: str, b: str) -> float:
        if not a or not b:
            return 0.0
        shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
        if shorter in longer:
            return 100.0
        return SequenceMatcher(None, shorter, longer).ratio() * 100.0

    def _token_set_ratio(a: str, b: str) -> float:
        sa, sb = set(a.split()), set(b.split())
        if not sa or not sb:
            return 0.0
        inter = " ".join(sorted(sa & sb))
        if inter:
            return max(_ratio(inter, " ".join(sorted(sa))), _ratio(inter, " ".join(sorted(sb))))
        return _ratio(a, b)


@dataclass
class CandidateScore:
    invoice_id: int
    transaction_id: int
    confidence_score: float
    proposed_category: str
    matched_amount: Decimal
    evidence: dict[str, Any] = field(default_factory=dict)


def score_invoice_transaction(
    *,
    invoice_id: int,
    invoice_number: Optional[str],
    invoice_date: Optional[date],
    invoice_total: Decimal,
    invoice_remaining: Decimal,
    buyer_name: Optional[str],
    seller_name: Optional[str],
    buyer_gstin: Optional[str],
    seller_gstin: Optional[str],
    business_gstin: Optional[str],
    transaction_id: int,
    transaction_date: date,
    transaction_description: str,
    transaction_reference: Optional[str],
    transaction_credit: Decimal,
    transaction_available: Decimal,
    amount_tolerance: Decimal = Decimal("1.00"),
    date_tolerance_days: int = 45,
    enable_partial_matching: bool = True,
    enable_fuzzy_name: bool = True,
) -> Optional[CandidateScore]:
    """Evaluate a candidate match and return full explainable evidence, or None if unrelated."""
    reasons: list[str] = []
    warnings: list[str] = []

    if transaction_available <= ZERO or invoice_remaining <= ZERO:
        return None

    credit_cmp = to_decimal(transaction_available)
    inv_cmp = to_decimal(invoice_remaining)
    amount_diff = credit_cmp - inv_cmp
    abs_diff = abs(amount_diff)

    # 1. Reference / invoice number matching (up to 40 pts)
    inv_norm = normalize_invoice_number(invoice_number)
    inv_core = strip_invoice_prefix(invoice_number)
    raw_inv_upper = (invoice_number or "").strip().upper()
    narration = f"{transaction_reference or ''} {transaction_description or ''}".upper()
    narration_norm = normalize_reference(narration)
    ref_norm = normalize_reference(transaction_reference)

    ref_score = 0.0
    ref_similarity = 0.0
    ref_exact = False

    if inv_norm and len(inv_norm) >= 3:
        if raw_inv_upper and raw_inv_upper in narration:
            ref_score = 40.0
            ref_similarity = 100.0
            ref_exact = True
            reasons.append(f"Exact invoice number '{invoice_number}' found in transaction narration/reference.")
        elif inv_norm in narration_norm:
            ref_score = 38.0
            ref_similarity = 96.0
            ref_exact = True
            reasons.append(f"Normalized invoice number '{invoice_number}' matched in transaction narration.")
        elif inv_core and len(inv_core) >= 3 and inv_core in narration_norm:
            # Ensure it's not a trivial tiny number inside a big UTR
            if len(inv_core) >= 4 or (ref_norm and inv_core == ref_norm):
                ref_score = 30.0
                ref_similarity = 82.0
                reasons.append(f"Core invoice identifier '{inv_core}' found in transaction narration.")
        elif ref_norm and len(ref_norm) >= 4:
            sim = max(_ratio(inv_norm, ref_norm), _partial_ratio(inv_norm, ref_norm))
            if sim >= 78.0:
                ref_similarity = round(sim, 1)
                ref_score = round((sim / 100.0) * 28.0, 1)
                reasons.append(f"High reference similarity ({sim:.0f}%) between '{invoice_number}' and '{transaction_reference}'.")

    # 2. Amount matching (up to 35 pts)
    amt_score = 0.0
    amt_relation = "MISMATCH"
    if abs_diff == ZERO:
        amt_score = 35.0
        amt_relation = "EXACT"
        reasons.append(f"Exact amount match: ₹{credit_cmp:.2f}.")
    elif abs_diff <= amount_tolerance:
        amt_score = 33.0
        amt_relation = "WITHIN_TOLERANCE"
        reasons.append(f"Amount within tolerance (difference ₹{abs_diff:.2f} ≤ ₹{amount_tolerance:.2f}).")
    elif credit_cmp < inv_cmp and enable_partial_matching:
        ratio_paid = float(credit_cmp / inv_cmp) if inv_cmp > ZERO else 0.0
        # Partial payments are only meaningful if there's reference or strong name evidence
        if ref_score >= 25.0 or (ratio_paid >= 0.05):
            amt_score = 18.0 if ref_score >= 25.0 else 8.0
            amt_relation = "PARTIAL"
            pct = ratio_paid * 100.0
            reasons.append(f"Partial payment candidate: ₹{credit_cmp:.2f} of remaining ₹{inv_cmp:.2f} ({pct:.1f}%).")
    elif credit_cmp > inv_cmp:
        over_ratio = float((credit_cmp - inv_cmp) / inv_cmp) if inv_cmp > ZERO else 1.0
        if ref_score >= 25.0 or over_ratio <= 0.10:
            amt_score = 15.0 if ref_score >= 25.0 else 6.0
            amt_relation = "OVERPAYMENT"
            warnings.append(f"Credit exceeds remaining invoice amount by ₹{abs_diff:.2f}.")

    # 3. Date proximity (up to 15 pts)
    date_score = 0.0
    date_diff_days: Optional[int] = None
    if invoice_date is not None:
        date_diff_days = (transaction_date - invoice_date).days
        if 0 <= date_diff_days <= 7:
            date_score = 15.0
            reasons.append(f"Payment received {date_diff_days} day(s) after invoice date.")
        elif 0 <= date_diff_days <= 30:
            date_score = 12.0
            reasons.append(f"Payment received {date_diff_days} day(s) after invoice date.")
        elif 0 <= date_diff_days <= date_tolerance_days:
            date_score = 9.0
            reasons.append(f"Payment within configured {date_tolerance_days}-day window ({date_diff_days} days).")
        elif -7 <= date_diff_days < 0:
            date_score = 10.0
            reasons.append(f"Advance payment received {abs(date_diff_days)} day(s) before invoice date.")
        elif -30 <= date_diff_days < -7:
            date_score = 4.0
            warnings.append(f"Transaction predates invoice by {abs(date_diff_days)} days.")
        else:
            date_score = 0.0
            warnings.append(f"Large date gap ({date_diff_days} days between invoice and transaction).")

    # 4. Counterparty name similarity (up to 15 pts)
    # For sales invoices, the paying party is typically the buyer; for purchase/fallback check both
    name_score = 0.0
    name_similarity = 0.0
    matched_party: Optional[str] = None
    if enable_fuzzy_name:
        desc_norm = normalize_business_name(transaction_description)
        # Prefer buyer name when business is the seller
        parties = [p for p in (buyer_name, seller_name) if p and p.strip()]
        for party in parties:
            p_norm = normalize_business_name(party)
            if not p_norm or len(p_norm) < 3 or not desc_norm:
                continue
            if p_norm in desc_norm:
                sim = 100.0
            else:
                sim = max(_token_set_ratio(p_norm, desc_norm), _partial_ratio(p_norm, desc_norm))
            if sim > name_similarity:
                name_similarity = sim
                matched_party = party
        if name_similarity >= 85.0:
            name_score = 15.0
            reasons.append(f"Strong party name match ({name_similarity:.0f}%) with '{matched_party}'.")
        elif name_similarity >= 68.0:
            name_score = 9.0
            reasons.append(f"Moderate party name similarity ({name_similarity:.0f}%) with '{matched_party}'.")

    # 5. GSTIN match bonus (up to 10 pts)
    gstin_matched = False
    gstin_score = 0.0
    biz_g = normalize_gstin(business_gstin)
    for g_label, g_val in (("Buyer GSTIN", buyer_gstin), ("Seller GSTIN", seller_gstin)):
        gn = normalize_gstin(g_val)
        if gn and len(gn) == 15 and gn != biz_g and gn in narration_norm:
            gstin_matched = True
            gstin_score = 10.0
            reasons.append(f"{g_label} '{gn}' found in bank transaction description.")
            break

    total_score = min(100.0, round(ref_score + amt_score + date_score + name_score + gstin_score, 1))

    # Avoid surfacing complete noise
    if amt_relation in ("PARTIAL", "OVERPAYMENT") and ref_score < 20.0 and name_score < 9.0 and not gstin_matched:
        return None
    if amt_relation == "MISMATCH" and ref_score < 25.0:
        return None
    if total_score < 35.0:
        return None

    # Classification
    if amt_relation in ("EXACT", "WITHIN_TOLERANCE"):
        if ref_exact and (date_diff_days is None or abs(date_diff_days) <= date_tolerance_days):
            category = "EXACT_MATCH"
        elif total_score >= 70.0:
            category = "STRONG_CANDIDATE"
        elif name_score >= 9.0 or date_score >= 9.0:
            category = "STRONG_CANDIDATE"
        else:
            category = "MANUAL_REVIEW_REQUIRED"
    elif amt_relation == "PARTIAL":
        if ref_exact or (ref_score >= 25.0) or (name_score >= 12.0 and date_score >= 9.0):
            category = "PARTIAL_PAYMENT"
        else:
            category = "MANUAL_REVIEW_REQUIRED"
    elif amt_relation == "OVERPAYMENT":
        if ref_exact or ref_score >= 25.0:
            category = "OVERPAYMENT"
        else:
            category = "MANUAL_REVIEW_REQUIRED"
    else:
        category = "MANUAL_REVIEW_REQUIRED"

    matched_amount = min(inv_cmp, credit_cmp) if amt_relation != "OVERPAYMENT" else credit_cmp

    evidence: dict[str, Any] = {
        "amount_relation": amt_relation,
        "invoice_remaining": f"{inv_cmp:.2f}",
        "invoice_total": f"{to_decimal(invoice_total):.2f}",
        "transaction_credit": f"{to_decimal(transaction_credit):.2f}",
        "transaction_available": f"{credit_cmp:.2f}",
        "amount_difference": f"{amount_diff:.2f}",
        "date_difference_days": date_diff_days,
        "reference_similarity": ref_similarity,
        "name_similarity": round(name_similarity, 1),
        "matched_party_name": matched_party,
        "gstin_matched": gstin_matched,
        "score_breakdown": {
            "reference": ref_score,
            "amount": amt_score,
            "date": date_score,
            "name": name_score,
            "gstin": gstin_score,
        },
        "reasons": reasons,
        "warnings": warnings,
    }

    return CandidateScore(
        invoice_id=invoice_id,
        transaction_id=transaction_id,
        confidence_score=total_score,
        proposed_category=category,
        matched_amount=matched_amount,
        evidence=evidence,
    )

"""Skema skala usaha (contracts 002 §2 ScaleResult, §3.4; FR-023–FR-028).

Tidak ada atribut skala tunggal (FR-025): hanya skala menurut modal dan menurut penjualan tahunan,
masing-masing dengan label dan alasan bila belum dapat ditentukan.
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.models.businesses import Business
from app.services.quality.scale import LAND_BUILDING_NOTE, ScaleRule, result_from_values


class ScaleCriterion(BaseModel):
    value: str
    label: str
    reason: str | None
    reason_label: str | None


class ScalePreviewOut(BaseModel):
    """ScaleResult tanpa `computed_at` (GET /api/scale-preview tidak menyimpan apa pun)."""

    by_capital: ScaleCriterion
    by_sales: ScaleCriterion
    rule_version: str
    rule_is_example: bool
    single_policy_status: str
    note: str


class ScaleResult(ScalePreviewOut):
    computed_at: datetime | None


class SinglePolicyOut(BaseModel):
    status: str


class ScaleRuleOut(BaseModel):
    version: str
    source_reference: str
    is_example: bool
    capital_upper_bounds: dict[str, int]
    sales_upper_bounds: dict[str, int]
    sales_band_ranges: dict[str, Any]
    single_policy: SinglePolicyOut
    note: str


def stored_scale(business: Business, rule: ScaleRule | None) -> ScaleResult | None:
    """ScaleResult dari kolom tersimpan; None hanya sebelum `recompute_scale` pertama."""
    if rule is None or business.scale_by_capital is None or business.scale_by_sales is None:
        return None
    return ScaleResult(**result_from_values(
        (business.scale_by_capital, business.scale_by_capital_reason),
        (business.scale_by_sales, business.scale_by_sales_reason),
        rule,
        business.scale_computed_at,
    ))


def scale_rule_out(rule: Any) -> ScaleRuleOut:
    content = rule.content or {}
    return ScaleRuleOut(
        version=rule.version_label,
        source_reference=rule.source_reference,
        is_example=rule.is_example,
        capital_upper_bounds=content["capital_upper_bounds"],
        sales_upper_bounds=content["sales_upper_bounds"],
        sales_band_ranges=content["sales_band_ranges"],
        single_policy=SinglePolicyOut(
            status=(content.get("single_policy") or {}).get("status", "BELUM_AKTIF")
        ),
        note=LAND_BUILDING_NOTE,
    )

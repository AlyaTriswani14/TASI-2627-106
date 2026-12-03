"""Validasi isian usaha tanpa basis data (T048; SC-006, FR-010–FR-017, research R10–R11, KT-12).

Lapis 1 (format) diuji lewat `parse_input` pada skema `BusinessInput`; lapis 2 (domain: wajib,
wilayah, penugasan desa, NIB bertentangan, kode pilihan) lewat `check_domain` dengan konteks
wilayah dan pilihan yang diberikan langsung. Semua nilai sintetis.
"""

import pytest

from app.schemas.businesses import BusinessInput, BusinessUpdateInput, StatusChangeInput
from app.services.validation import DomainContext, check_domain, parse_input
from app.settings import DEFAULT_REQUIRED_SUBMIT_FIELDS

VILLAGE_A = "99.99.01.2001"
VILLAGE_A2 = "99.99.01.2002"
VILLAGE_B = "99.99.02.2001"
DISTRICT_1 = "99.99.01"
DISTRICT_2 = "99.99.02"

MSG_NIK = "NIK harus tepat 16 digit angka tanpa spasi."
MSG_NIB = "NIB harus tepat 13 digit angka."
MSG_PHONE = (
    "Nomor telepon hanya berisi angka dengan tanda + opsional di awal, maksimal 20 karakter."
)
MSG_CAPITAL = "Modal harus bilangan bulat rupiah penuh tanpa tanda minus, mis. 2500000."
MSG_YEARS = "Lama usaha harus bilangan bulat tahun, 0 atau lebih."
MSG_REQUIRED = "Isian ini wajib diisi."
MSG_OPTION = "Pilih dari daftar yang tersedia."
MSG_NIB_CONFLICT = "Nomor NIB diisi padahal usaha dinyatakan tidak memiliki NIB."


def valid_input(**overrides) -> dict:
    data = {
        "district_code": DISTRICT_1,
        "village_code": VILLAGE_A,
        "owner_name": "Pengusaha Contoh Validasi",
        "nik": "0999010101900001",
        "phone": "080012345678",
        "address": "Jalan Contoh No. 1",
        "business_name": "Usaha Contoh Validasi",
        "business_type_raw": "tenun ulos",
        "main_product_description": "kain tenun",
        "years_operating": 3,
        "capital_idr": 2_500_000,
        "annual_sales_band": "S1",
        "has_nib": True,
        "nib": "0123456789012",
        "has_pirt": False,
        "has_halal": None,
        "marketing_channels": ["LANGSUNG"],
        "training_history": [],
    }
    data.update(overrides)
    return data


def context(required=DEFAULT_REQUIRED_SUBMIT_FIELDS, assigned=VILLAGE_A) -> DomainContext:
    return DomainContext(
        required_fields=tuple(required),
        districts=frozenset({DISTRICT_1, DISTRICT_2}),
        villages={VILLAGE_A: DISTRICT_1, VILLAGE_A2: DISTRICT_1, VILLAGE_B: DISTRICT_2},
        assigned_village=assigned,
        annual_sales_bands=frozenset({"S1", "S2"}),
        marketing_channels=frozenset({"LANGSUNG", "MEDSOS"}),
        training_history=frozenset({"PRODUKSI"}),
    )


def errors_for(raw: dict, ctx: DomainContext | None = None, model=BusinessInput) -> dict[str, str]:
    """Gabungan lapis format lalu domain, seperti alur layanan."""
    data, errors = parse_input(model, raw)
    if data is None:
        return {e.field: e.message for e in errors}
    return {e.field: e.message for e in check_domain(data, ctx or context())}


def test_valid_input_accepted() -> None:
    assert errors_for(valid_input()) == {}


# --- NIK ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "nik", ["099901010190000", "09990101019000011", "09990101019000a1", "0999 0101 9000 01",
            " 0999010101900001", "", None],
)
def test_nik_invalid_or_empty_rejected(nik) -> None:
    errors = errors_for(valid_input(nik=nik))
    assert set(errors) == {"nik"}
    assert errors["nik"] in (MSG_NIK, MSG_REQUIRED)


def test_nik_empty_is_required_message() -> None:
    assert errors_for(valid_input(nik=None)) == {"nik": MSG_REQUIRED}
    assert errors_for(valid_input(nik="")) == {"nik": MSG_REQUIRED}


def test_nik_format_message() -> None:
    assert errors_for(valid_input(nik="099901010190000")) == {"nik": MSG_NIK}


def test_nik_number_type_rejected() -> None:
    assert errors_for(valid_input(nik=999010101900001)) == {"nik": MSG_NIK}


# --- NIB ------------------------------------------------------------------------------------


@pytest.mark.parametrize("nib", ["012345678901", "01234567890123", "01234567890ab"])
def test_nib_bad_format_rejected(nib: str) -> None:
    assert errors_for(valid_input(nib=nib)) == {"nib": MSG_NIB}


@pytest.mark.parametrize("nib", [None, ""])
def test_nib_empty_accepted(nib) -> None:
    assert errors_for(valid_input(nib=nib)) == {}
    assert errors_for(valid_input(has_nib=None, nib=nib)) == {}


def test_nib_conflict_rejected() -> None:
    assert errors_for(valid_input(has_nib=False, nib="0123456789012")) == {
        "nib": MSG_NIB_CONFLICT
    }


def test_has_nib_true_without_number_accepted() -> None:
    assert errors_for(valid_input(has_nib=True, nib=None)) == {}


def test_nib_keeps_leading_zero() -> None:
    data, errors = parse_input(BusinessInput, valid_input(nib="0000000000001"))
    assert errors == [] and data is not None and data.nib == "0000000000001"


# --- Telepon --------------------------------------------------------------------------------


@pytest.mark.parametrize("phone", ["0800abc", "08+0012345", "0800 1234", "+", "1" * 21])
def test_phone_invalid_rejected(phone: str) -> None:
    assert errors_for(valid_input(phone=phone)) == {"phone": MSG_PHONE}


@pytest.mark.parametrize("phone", ["080012345678", "+6280012345678", None])
def test_phone_valid_preserved(phone) -> None:
    data, errors = parse_input(BusinessInput, valid_input(phone=phone))
    assert errors == [] and data is not None and data.phone == phone


# --- Modal ----------------------------------------------------------------------------------


@pytest.mark.parametrize("capital", [-5, 2.5, "2,5 jt", "2.5jt", "2500000", True, 2.0])
def test_capital_invalid_rejected_with_format_message(capital) -> None:
    assert errors_for(valid_input(capital_idr=capital)) == {"capital_idr": MSG_CAPITAL}


def test_capital_zero_accepted() -> None:
    data, errors = parse_input(BusinessInput, valid_input(capital_idr=0))
    assert errors == [] and data is not None and data.capital_idr == 0
    assert check_domain(data, context()) == []


def test_capital_empty_rejected_as_required_not_zero() -> None:
    data, errors = parse_input(BusinessInput, valid_input(capital_idr=None))
    assert errors == [] and data is not None and data.capital_idr is None
    assert {e.field: e.message for e in check_domain(data, context())} == {
        "capital_idr": MSG_REQUIRED
    }


def test_capital_above_safe_integer_rejected() -> None:
    assert errors_for(valid_input(capital_idr=2**53)) == {"capital_idr": MSG_CAPITAL}


# --- Lama usaha -----------------------------------------------------------------------------


@pytest.mark.parametrize("years", [-1, 1.5, "3", False])
def test_years_invalid_rejected(years) -> None:
    assert errors_for(valid_input(years_operating=years)) == {"years_operating": MSG_YEARS}


@pytest.mark.parametrize("years", [0, 40, None])
def test_years_valid_accepted(years) -> None:
    assert errors_for(valid_input(years_operating=years)) == {}


# --- Batas panjang (KT-12): ditolak, tidak dipotong ------------------------------------------


@pytest.mark.parametrize(
    ("field", "limit"),
    [
        ("owner_name", 150),
        ("business_name", 150),
        ("business_type_raw", 200),
        ("address", 500),
        ("main_product_description", 1000),
    ],
)
def test_text_over_limit_rejected_not_truncated(field: str, limit: int) -> None:
    ok, errors = parse_input(BusinessInput, valid_input(**{field: "x" * limit}))
    assert errors == [] and ok is not None and getattr(ok, field) == "x" * limit
    too_long = errors_for(valid_input(**{field: "x" * (limit + 1)}))
    assert set(too_long) == {field}
    assert f"maksimal {limit:,}".replace(",", ".") in too_long[field]


# --- Kode pilihan ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"annual_sales_band": "TIDAK_ADA"},
        {"marketing_channels": ["LANGSUNG", "TIDAK_ADA"]},
        {"training_history": ["TIDAK_ADA"]},
    ],
)
def test_unknown_option_code_rejected(overrides: dict) -> None:
    errors = errors_for(valid_input(**overrides))
    assert errors == {next(iter(overrides)): MSG_OPTION}


@pytest.mark.parametrize(
    "overrides",
    [{"marketing_channels": "LANGSUNG"}, {"marketing_channels": [1]}, {"has_pirt": "ya"}],
)
def test_option_type_errors_rejected(overrides: dict) -> None:
    field = next(iter(overrides))
    assert set(errors_for(valid_input(**overrides))) == {field}


# --- Wilayah --------------------------------------------------------------------------------


def test_village_not_in_district_rejected() -> None:
    errors = errors_for(valid_input(district_code=DISTRICT_2, village_code=VILLAGE_A))
    assert set(errors) == {"village_code"}


def test_unknown_district_rejected() -> None:
    errors = errors_for(valid_input(district_code="99.99.99", village_code=VILLAGE_A))
    assert set(errors) >= {"district_code"}


def test_village_outside_assignment_rejected() -> None:
    errors = errors_for(valid_input(village_code=VILLAGE_A2))
    assert errors == {"village_code": "Desa harus sama dengan desa penugasan Anda."}
    errors = errors_for(valid_input(district_code=DISTRICT_2, village_code=VILLAGE_B))
    assert errors == {"village_code": "Desa harus sama dengan desa penugasan Anda."}


def test_region_missing_rejected_by_format_layer() -> None:
    raw = valid_input()
    del raw["district_code"], raw["village_code"]
    errors = errors_for(raw)
    assert set(errors) == {"district_code", "village_code"}


# --- Atribut wajib dari konfigurasi ---------------------------------------------------------


def test_default_required_fields_each_reported() -> None:
    raw = valid_input(owner_name=None, business_type_raw="   ", capital_idr=None, nik=None)
    assert errors_for(raw) == {
        "owner_name": MSG_REQUIRED,
        "business_type_raw": MSG_REQUIRED,
        "capital_idr": MSG_REQUIRED,
        "nik": MSG_REQUIRED,
    }


def test_optional_fields_may_be_empty() -> None:
    raw = valid_input(
        phone=None, address=None, business_name=None, main_product_description=None,
        years_operating=None, annual_sales_band=None, has_nib=None, nib=None, has_pirt=None,
        marketing_channels=[], training_history=[],
    )
    assert errors_for(raw) == {}


def test_changing_required_fields_changes_only_required_rule() -> None:
    custom = context(required=["owner_name", "district_code", "village_code", "phone"])
    # NIK dan modal tidak lagi wajib, telepon menjadi wajib.
    assert errors_for(valid_input(nik=None, capital_idr=None, phone=None), custom) == {
        "phone": MSG_REQUIRED
    }
    # Aturan format tetap berlaku walau atribut tidak wajib.
    assert errors_for(valid_input(nik="123", phone="0800"), custom) == {"nik": MSG_NIK}
    assert errors_for(valid_input(capital_idr=-1), custom) == {"capital_idr": MSG_CAPITAL}


def test_warn_mode_skips_required_but_keeps_other_rules() -> None:
    data, _ = parse_input(BusinessInput, valid_input(owner_name=None, capital_idr=None))
    assert data is not None
    assert check_domain(data, context(), mode="warn") == []
    data, _ = parse_input(BusinessInput, valid_input(has_nib=False, nib="0123456789012"))
    assert data is not None
    assert [e.field for e in check_domain(data, context(), mode="warn")] == ["nib"]


# --- Atribut tak dikenal, PUT, dan ubah status ----------------------------------------------


def test_unknown_attribute_rejected() -> None:
    assert errors_for(valid_input(kolom_lain="x")) == {"kolom_lain": "Isian ini tidak dikenal."}


def test_operational_status_not_accepted_in_update() -> None:
    errors = errors_for(valid_input(revision=1, operational_status="BERHENTI"),
                        model=BusinessUpdateInput)
    assert errors == {"operational_status": "Isian ini tidak dikenal."}


@pytest.mark.parametrize("reason", [None, "KOREKSI_ISIAN", "PEMUTAKHIRAN_USAHA"])
def test_update_change_reason_optional_codes(reason) -> None:
    raw = valid_input(revision=1, change_reason=reason)
    assert errors_for(raw, model=BusinessUpdateInput) == {}
    raw = valid_input(revision=1)
    assert errors_for(raw, model=BusinessUpdateInput) == {}


@pytest.mark.parametrize("reason", ["", "   ", "karena salah ketik", "KOREKSI_STATUS"])
def test_update_change_reason_invalid(reason: str) -> None:
    errors = errors_for(valid_input(revision=1, change_reason=reason), model=BusinessUpdateInput)
    assert errors == {
        "change_reason": "Alasan perubahan harus dipilih dari daftar, atau dikosongkan."
    }


def test_update_requires_revision() -> None:
    errors = errors_for(valid_input(), model=BusinessUpdateInput)
    assert errors == {"revision": "Nomor revisi tidak sesuai. Muat ulang halaman lalu coba lagi."}


def test_status_missing_reason_uses_field_message() -> None:
    data, errors = parse_input(StatusChangeInput, {"operational_status": "BERHENTI", "revision": 1})
    assert data is None
    assert [(e.field, e.message) for e in errors] == [
        ("reason", "Pilih alasan perubahan status dari daftar.")
    ]


@pytest.mark.parametrize(
    ("raw", "field"),
    [
        ({"operational_status": "BERHENTI", "revision": 1}, "reason"),
        ({"operational_status": "BERHENTI", "reason": None, "revision": 1}, "reason"),
        ({"operational_status": "BERHENTI", "reason": "tutup", "revision": 1}, "reason"),
        ({"operational_status": "BERHENTI", "reason": "KOREKSI_ISIAN", "revision": 1}, "reason"),
        ({"operational_status": "TUTUP", "reason": "KOREKSI_STATUS", "revision": 1},
         "operational_status"),
        ({"operational_status": "PINDAH", "reason": "KOREKSI_STATUS"}, "revision"),
    ],
)
def test_status_change_input_rules(raw: dict, field: str) -> None:
    data, errors = parse_input(StatusChangeInput, raw)
    assert data is None
    assert [e.field for e in errors] == [field]


def test_status_change_valid() -> None:
    data, errors = parse_input(
        StatusChangeInput,
        {"operational_status": "PINDAH", "reason": "PERUBAHAN_KEADAAN_USAHA", "revision": 2},
    )
    assert errors == [] and data is not None and data.reason == "PERUBAHAN_KEADAAN_USAHA"


def test_messages_never_echo_input() -> None:
    marker = "0999888877776666"
    _, errors = parse_input(
        BusinessInput, valid_input(nik=marker + "1", owner_name=marker * 20, capital_idr=marker)
    )
    assert errors and all(marker not in e.message for e in errors)

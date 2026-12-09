"""Hitung ulang skala usaha: `uv run python -m app.services.quality.recompute_scale` (R14; T089).

Memperbarui usaha yang `scale_rule_version_id` kosong atau berbeda dari versi `SKALA_USAHA` aktif,
atau yang `scale_logic_version` berbeda dari versi logika kode. Dijalankan setelah migrasi dan
setiap kali versi aturan diganti. Skala adalah nilai turunan, jadi hitung ulang **tidak** membuat
revisi usaha atau kejadian audit dan tidak mengubah `revision`, `updated_at`, atau isian pengguna
(tafsiran 4). Hasil tetap dapat ditelusuri lewat versi aturan, versi logika, dan waktu hitung.
Keluaran hanya jumlah usaha yang diperbarui (tanpa data usaha).
"""

import argparse

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.db import new_session
from app.models.businesses import Business
from app.services.quality.rules import load_active_rule
from app.services.quality.scale import SCALE_LOGIC_VERSION, scale_columns


def recompute(db: Session) -> int:
    """Hitung ulang usaha yang hasil skalanya bukan dari aturan dan logika aktif; commit."""
    rule = load_active_rule(db, "SKALA_USAHA")
    stale = db.execute(
        select(Business.id, Business.capital_idr, Business.annual_sales_band)
        .where(
            or_(
                Business.scale_rule_version_id.is_(None),
                Business.scale_rule_version_id != rule.id,
                Business.scale_logic_version.is_distinct_from(SCALE_LOGIC_VERSION),
            )
        )
        .with_for_update()
    ).all()
    now = db.scalar(select(func.now()))
    for business_id, capital, band in stale:
        db.execute(
            update(Business)
            .where(Business.id == business_id)
            .values(**scale_columns(capital, band, rule, computed_at=now))
            .execution_options(synchronize_session=False)
        )
    db.commit()
    return len(stale)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Menghitung ulang skala usaha dengan aturan SKALA_USAHA aktif."
    )
    parser.parse_args(argv)
    session = new_session()
    try:
        count = recompute(session)
    finally:
        session.close()
    print(f"Skala dihitung ulang: {count} usaha diperbarui.")


if __name__ == "__main__":
    main()

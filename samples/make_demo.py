"""Build the demo package: samples/project_alpha/*.pdf (all fictional)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generator import BidParams, Datasheet, SpecParams, bid_text, datasheet_text, spec_text, to_pdf  # noqa: E402

OUT = Path(__file__).resolve().parent / "project_alpha"


def build(out: Path = OUT) -> Path:
    spec = SpecParams()
    ds_a = Datasheet("Alderbank Electric", "PowerFrame AB-4", "AB4-SWB-4000", sccr_ka=50)
    ds_b = Datasheet("Brightwater Power Equipment", "BW Guardline", "BWG-4000-SB", sccr_ka=65)
    ds_c = Datasheet("Coldspring Switchgear", "CS-Vector", "CSV-40-SWB", sccr_ka=65, bus="aluminum")

    bids = [
        BidParams(vendor="Alderbank Electric Supply (fictional)", letter="A", city="Pune, India", quote_no="AES-26-1187",
                  equipment=412500, product=ds_a,
                  scope={"freight": ("excluded", 0), "startup_commissioning": ("excluded", 0),
                         "field_testing": ("excluded", 0), "training": ("included",)},
                  sccr_claim_ka=65, warranty_text="18 months from date of shipment",
                  lead=(30, 34, "approval"), validity_days=15, escalation=True, bury_exclusions_in_terms=True),
        BidParams(vendor="Brightwater Power Equipment (fictional)", letter="B", city="Ahmedabad, India", quote_no="BPE-Q-55021",
                  equipment=413400, product=ds_b,
                  scope={"freight": ("priced", 9800), "startup_commissioning": ("priced", 14500),
                         "field_testing": ("priced", 11200), "training": ("included",), "spare_parts": ("included",)},
                  lead=(26, 26, "ARO"), validity_days=60),
        BidParams(vendor="Coldspring Switchgear Co. (fictional)", letter="C", city="Chennai, India", quote_no="CSC-2026-0412",
                  equipment=402600, product=ds_c,
                  scope={"freight": ("priced", 12400), "startup_commissioning": ("priced", 16000),
                         "training": ("included",), "spare_parts": ("included",)},
                  bus_claim="tin-plated aluminum (standard construction)", training_text="Owner training: 4 hours on site, included",
                  lead=(38, 42, "ARO"), validity_days=30,
                  lead_condition="Lead time is subject to factory capacity at time of order."),
    ]
    to_pdf(spec_text(spec), out / "spec_26_24_13_switchboards.pdf")
    for b, ds in zip(bids, (ds_a, ds_b, ds_c)):
        slug = b.vendor.split()[0].lower()
        to_pdf(bid_text(b, spec.project), out / f"bid_{slug}.pdf")
        to_pdf(datasheet_text(ds), out / f"datasheet_{slug}.pdf")
    return out


if __name__ == "__main__":
    print("wrote", build())

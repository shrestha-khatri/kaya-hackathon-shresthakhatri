"""Synthetic document generator for the demo package and the benchmark.

All companies, products and model numbers produced here are FICTIONAL and every
document is stamped as a synthetic sample. The specification structure follows the
public CSI MasterFormat section layout (Section 26 24 13, Switchboards) and cites
real public standards (UL 891, NEC 240.87, ANSI/NETA ATS) by name only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from fpdf import FPDF

STAMP = "SYNTHETIC SAMPLE DOCUMENT - fictional company and products, generated for testing BidProof."

LABEL = {
    "freight": "Freight to jobsite",
    "startup_commissioning": "Manufacturer start-up and commissioning",
    "field_testing": "Field acceptance testing per ANSI/NETA ATS",
    "training": "Owner training",
    "spare_parts": "Spare parts per specification",
}

EXCLUSION_PHRASES = {
    "freight": ["Prices are FOB factory; freight to jobsite by others.",
                "Freight is not included. Equipment is quoted FOB shipping point.",
                "Shipping and freight charges are excluded from this proposal."],
    "startup_commissioning": ["Start-up services are not included and can be quoted separately.",
                              "Manufacturer field service for start-up and commissioning is excluded.",
                              "Commissioning and start-up by others."],
    "field_testing": ["NETA acceptance testing by others.",
                      "Field testing is excluded from this proposal.",
                      "Third-party field acceptance testing is not in our scope."],
    "training": ["Owner training is not included.", "Training by others."],
    "spare_parts": ["Spare parts are excluded.", "Spares not included unless listed above."],
}


@dataclass
class SpecParams:
    project: str = "Project Alpha - Hyperscale Data Center, Building 2"
    sccr_ka: int = 65
    ampacity: int = 4000
    warranty_months: int = 24
    training_hours: int = 8
    need_by: str = "2027-08-16"
    submittal_prep_days: int = 14
    review_days: int = 14


@dataclass
class Datasheet:
    manufacturer: str
    series: str
    model: str
    sccr_ka: int
    bus: str = "copper"            # standard bus material
    max_ampacity: int = 5000


@dataclass
class BidParams:
    vendor: str
    letter: str
    city: str
    quote_no: str
    total: float = 0.0             # computed if 0
    equipment: float = 400000
    product: Datasheet | None = None
    scope: dict = field(default_factory=dict)  # cat -> ("priced", amt) | ("included",) | ("excluded", phrase_idx) | ("silent",)
    sccr_claim_ka: int = 65
    bus_claim: str = "copper, silver-plated"
    warranty_text: str = "24 months from substantial completion"
    training_text: str | None = None
    lead: tuple = (26, 26, "ARO")  # min, max, basis ARO|approval|none
    validity_days: int = 60
    escalation: bool = False
    bury_exclusions_in_terms: bool = False
    lead_condition: str | None = None


def _fmt(d: str) -> str:
    return date.fromisoformat(d).strftime("%B %d, %Y").replace(" 0", " ")


def spec_text(p: SpecParams) -> str:
    return f"""SECTION 26 24 13 - LOW-VOLTAGE SWITCHBOARDS
{p.project}
{STAMP}

PART 1 - GENERAL
1.1 SUMMARY
A. Furnish service entrance switchboards SWBD-2A and SWBD-2B for the Building 2 electrical rooms.
1.2 SUBMITTALS
A. Submit shop drawings and product data within {p.submittal_prep_days} days after award.
B. Engineer review period is {p.review_days} days. Release for manufacture only after approved submittals.
1.3 DELIVERY
A. Switchboards shall be delivered to the jobsite no later than {_fmt(p.need_by)}.
B. Pricing shall be FOB jobsite with freight included.
1.4 WARRANTY
A. Manufacturer warranty shall be not less than {p.warranty_months} months from date of substantial completion.

PART 2 - PRODUCTS
2.1 RATINGS
A. System voltage: 480Y/277 V, 3-phase, 4-wire, 60 Hz.
B. Main bus ampacity: {p.ampacity} A.
C. Short-circuit rating: fully rated, not less than {p.sccr_ka} kA symmetrical at 480 V.
2.2 CONSTRUCTION
A. Switchboards shall be listed to UL 891 and so labeled.
B. Bus bars shall be copper, silver-plated. Aluminum bus is not acceptable.
C. Enclosure: NEMA 1, front accessible.
2.3 FEATURES
A. Main breaker: electronic trip unit with LSIG functions.
B. Arc energy reduction maintenance switch in accordance with NEC 240.87.
C. Integral surge protective device rated 200 kA per phase.

PART 3 - EXECUTION AND SERVICES
3.1 SERVICES BY SUPPLIER
A. Supplier shall include manufacturer start-up and commissioning by a factory-trained service engineer.
B. Supplier shall include field acceptance testing per ANSI/NETA ATS.
C. Supplier shall provide {p.training_hours} hours of on-site owner training.
D. Supplier shall furnish one spare trip unit of each type and size.
END OF SECTION
"""


def datasheet_text(d: Datasheet) -> str:
    other = "aluminum" if d.bus == "copper" else "copper"
    return f"""{d.manufacturer} - {d.series} Low-Voltage Switchboards
Product Data Sheet - Catalog {d.model}
{STAMP}

General
The {d.series} switchboard is a front-accessible, UL 891 listed switchboard for 480Y/277 V systems.

Ratings
Main bus: up to {d.max_ampacity} A.
Short-circuit withstand rating: {d.sccr_ka} kA symmetrical at 480 VAC.
Voltage: 600 VAC maximum.

Construction
Standard bus material: {d.bus}, {'silver-plated' if d.bus == 'copper' else 'tin-plated'}.
Optional bus material: {other} (consult factory, extended lead time).
Enclosure: NEMA 1 standard.

Features
Electronic trip units with LSI or LSIG functions.
Arc energy reduction maintenance switch available.
Integral surge protective device, up to 200 kA per phase.
"""


def bid_text(b: BidParams, project: str) -> str:
    lines_priced, notes, excl = [], [], []
    for cat, st in b.scope.items():
        kind = st[0]
        if kind == "priced":
            lines_priced.append(f"{LABEL[cat]}: ${st[1]:,.0f}")
        elif kind == "included":
            txt = b.training_text if (cat == "training" and b.training_text) else f"{LABEL[cat]}: included"
            lines_priced.append(txt)
        elif kind == "excluded":
            excl.append(EXCLUSION_PHRASES[cat][st[1] % len(EXCLUSION_PHRASES[cat])])
    total = b.total or b.equipment + sum(st[1] for st in b.scope.values() if st[0] == "priced")
    lead_min, lead_max, basis = b.lead
    lead_rng = f"{lead_min} weeks" if lead_min == lead_max else f"{lead_min}-{lead_max} weeks"
    lead_txt = {"ARO": f"{lead_rng} after receipt of order", "approval": f"{lead_rng} after approval of submittals",
                "none": lead_rng}[basis]
    p = b.product
    terms = [f"1. Pricing is valid for {b.validity_days} days from the date of this proposal.",
             "2. Payment terms: net 30 days."]
    if b.escalation:
        terms.append("3. Copper and steel price adjustment will be applied at time of release for manufacture.")
    if b.lead_condition:
        terms.append(f"{len(terms) + 1}. {b.lead_condition}")
    if b.bury_exclusions_in_terms:
        for e in excl:
            terms.append(f"{len(terms) + 1}. {e}")
        excl_block = "None other than noted in terms and conditions."
    else:
        excl_block = "\n".join(f"- {e}" for e in excl) or "None."

    return f"""{b.vendor}
{b.city}
PROPOSAL {b.quote_no}
{STAMP}

Project: {project}
Re: Section 26 24 13 - Low-Voltage Switchboards SWBD-2A and SWBD-2B

We are pleased to offer the following:

Equipment
Two (2) {p.manufacturer} {p.series} switchboards, catalog {p.model}, 480Y/277 V, 4000 A main bus.
Short-circuit rating: {b.sccr_claim_ka} kA symmetrical.
Bus: {b.bus_claim}.
Enclosure: NEMA 1. Main breaker with electronic LSIG trip unit and arc energy reduction maintenance switch.
Integral SPD 200 kA per phase.

Pricing
Equipment (2 switchboards): ${b.equipment:,.0f}
{chr(10).join(lines_priced)}
Total lump sum price: ${total:,.0f}

Warranty: {b.warranty_text}.
Lead time: {lead_txt}.

Clarifications and exclusions
{excl_block}

Terms and conditions
{chr(10).join(terms)}

Sincerely,
{b.vendor} - Sales Engineering
"""


def to_pdf(text: str, path: Path) -> Path:
    pdf = FPDF()
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    for line in text.splitlines():
        if line.isupper() and line.strip():
            pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(0, 5, line.encode("latin-1", "replace").decode("latin-1") or " ", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=10)
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.output(str(path))
    return path

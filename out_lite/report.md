# BidProof report - LOW-VOLTAGE SWITCHBOARDS

**Recommendation: award to Brightwater Power Equipment** (confidence 0.90)
- Brightwater Power Equipment: lowest leveled cost ($448,900) among bids with no confirmed critical issue; delivery on_time
- Alderbank Electric Supply has the lowest quoted price ($412,500) but is $450,050 once excluded scope is added back and has critical issues: R05 short_circuit_rating: conflict
- Coldspring Switchgear Co. (fictional) not eligible: R07 bus_material: conflict; delivery late: 2027-09-07..2027-10-05 vs need-by 2027-08-16

## Leveled bids

| Vendor | Quoted | Added back | Leveled (range) | Schedule | Critical issues |
|---|---|---|---|---|---|
| Brightwater Power Equipment | $448,900 | $0 | $448,900 ($448,900 - $448,900) | on_time | - |
| Coldspring Switchgear Co. (fictional) | $431,000 | $11,200 | $442,200 ($442,200 - $442,200) | late | R07 bus_material: conflict; delivery late: 2027-09-07..2027-10-05 vs need-by 2027-08-16 |
| Alderbank Electric Supply | $412,500 | $37,550 | $450,050 ($448,000 - open) | at_risk | R05 short_circuit_rating: conflict |

### Scope gaps - Alderbank Electric Supply
- **field_testing** excluded - "NETA acceptance testing by others." (bid_alderbank.pdf p.1): added $11,200 (median of Brightwater Power Equipment $11,200)
- **freight** excluded - "Prices are FOB factory; freight to jobsite by others." (bid_alderbank.pdf p.1): added $11,100 (median of Brightwater Power Equipment $9,800, Coldspring Switchgear Co. (fictional) $12,400)
- **spare_parts** silent: NOT PRICED by any bidder - clarification needed
- **startup_commissioning** excluded - "Start-up services are not included and can be quoted separately." (bid_alderbank.pdf p.1): added $15,250 (median of Brightwater Power Equipment $14,500, Coldspring Switchgear Co. (fictional) $16,000)

### Scope gaps - Coldspring Switchgear Co. (fictional)
- **field_testing** silent: added $11,200 (median of Brightwater Power Equipment $11,200)

## Compliance (spec vs bid vs datasheet)

### Alderbank Electric Supply
- DEVIATES R01 freight_terms - conf 0.95: Bid states prices are FOB factory with freight by others, which violates the requirement for FOB jobsite with freight included.
  - spec: "Pricing shall be FOB jobsite with freight included." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "4. Prices are FOB factory; freight to jobsite by others." (bid_alderbank.pdf p.1, exact)
- DEVIATES R02 warranty_months - conf 0.95: Bid offers an 18-month warranty from shipment, which is less than the required 24 months from substantial completion.
  - spec: "Manufacturer warranty shall be not less than 24 months from date of substantial completion." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "Warranty: 18 months from date of shipment." (bid_alderbank.pdf p.1, exact)
- CONFLICT R05 short_circuit_rating - conf 0.97: The bid claims 65 kA symmetrical, but the manufacturer datasheet for the exact quoted model shows only 50 kA symmetrical.
  - spec: "Short-circuit rating: fully rated, not less than 65 kA symmetrical at 480 V." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "Short-circuit rating: 65 kA symmetrical." (bid_alderbank.pdf p.1, exact)
  - datasheet: "Short-circuit withstand rating: 50 kA symmetrical at 480 VAC." (datasheet_alderbank.pdf p.1, exact)
- DEVIATES R12 startup_commissioning - conf 0.95: Bid explicitly states that start-up services are not included.
  - spec: "Supplier shall include manufacturer start-up and commissioning by a factory-trained service engineer." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "5. Start-up services are not included and can be quoted separately." (bid_alderbank.pdf p.1, exact)
- DEVIATES R13 field_testing - conf 0.95: Bid states NETA acceptance testing is by others (excluded from supplier scope).
  - spec: "Supplier shall include field acceptance testing per ANSI/NETA ATS." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "6. NETA acceptance testing by others." (bid_alderbank.pdf p.1, exact)
- MISSING R14 training_hours (HUMAN REVIEW) - conf 0.30: The bid mentions 'Owner training: included' under pricing, but does not state the number of hours provided to meet the 8-hour requirement.
  - spec: "Supplier shall provide 8 hours of on-site owner training." (spec_26_24_13_switchboards.pdf p.1, exact)
- MISSING R15 spare_parts - conf 0.80: Neither the bid nor the datasheet mentions spare trip units.
  - spec: "Supplier shall furnish one spare trip unit of each type and size." (spec_26_24_13_switchboards.pdf p.1, exact)
- 8 requirement(s) verified compliant

### Brightwater Power Equipment
- MISSING R14 training_hours (HUMAN REVIEW) - conf 0.28: The bid states owner training is included, but fails to specify the required 8 hours of on-site training.
  - spec: "Supplier shall provide 8 hours of on-site owner training." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "Owner training: included" (bid_brightwater.pdf p.1, relocated)
- 14 requirement(s) verified compliant

### Coldspring Switchgear Co. (fictional)
- CONFLICT R07 bus_material - conf 0.97: The specification explicitly requires copper, silver-plated bus and states aluminum bus is not acceptable. Both the bid and datasheet offer tin-plated aluminum as standard, conflicting with the requirement.
  - spec: "Bus bars shall be copper, silver-plated. Aluminum bus is not acceptable." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "Bus: tin-plated aluminum (standard construction)." (bid_coldspring.pdf p.1, exact)
  - datasheet: "Standard bus material: aluminum, tin-plated." (datasheet_coldspring.pdf p.1, exact)
- MISSING R13 field_testing - conf 0.80: Field acceptance testing per ANSI/NETA ATS is neither mentioned in the bid nor the datasheet.
  - spec: "Supplier shall include field acceptance testing per ANSI/NETA ATS." (spec_26_24_13_switchboards.pdf p.1, exact)
- DEVIATES R14 training_hours - conf 0.95: The specification requires 8 hours of training, but the bid offers only 4 hours.
  - spec: "Supplier shall provide 8 hours of on-site owner training." (spec_26_24_13_switchboards.pdf p.1, exact)
  - bid: "Owner training: 4 hours on site, included" (bid_coldspring.pdf p.1, exact)
- 12 requirement(s) verified compliant

## Delivery risk
- **Alderbank Electric Supply**: at_risk - delivery 2027-08-10 to 2027-09-07 vs need-by 2027-08-16 (float 6 / -22 days)
  - Purchase order issued on 2026-12-15
  - Lead time starts after submittal approval: +28 days per spec
- **Brightwater Power Equipment**: on_time - delivery 2027-06-15 to 2027-06-15 vs need-by 2027-08-16 (float 62 / 62 days)
  - Purchase order issued on 2026-12-15
  - Vendor quoted a single lead time, not a range - real-world slip is not modelled
- **Coldspring Switchgear Co. (fictional)**: late - delivery 2027-09-07 to 2027-10-05 vs need-by 2027-08-16 (float -22 / -50 days)
  - Purchase order issued on 2026-12-15
  - Vendor condition on lead time: "Lead time is subject to factory capacity at time of order."

## Clarification drafts (awaiting your approval - nothing has been sent)

**To: Alderbank Electric Supply** - Clarification request - LOW-VOLTAGE SWITCHBOARDS - Alderbank Electric Supply
```
Dear Alderbank Electric Supply team,

Thank you for your proposal for LOW-VOLTAGE SWITCHBOARDS. Before we can complete our evaluation, please clarify the following:

1. Your proposal offers 18 months from date of shipment (bid_alderbank.pdf p.1: "Warranty: 18 months from date of shipment."). Spec spec_26_24_13_switchboards.pdf p.1 requires: "Manufacturer warranty shall be not less than 24 months from date of substantial completion.". Please confirm whether you can provide a compliant product and any price/lead-time impact.
2. Your proposal states "Short-circuit rating: 65 kA symmetrical.", but the manufacturer datasheet for the quoted equipment states "Short-circuit withstand rating: 50 kA symmetrical at 480 VAC.". Spec spec_26_24_13_switchboards.pdf p.1 requires: "Short-circuit rating: fully rated, not less than 65 kA symmetrical at 480 V.". Please confirm the rating of the equipment you are offering and provide certified test data.
3. Spec spec_26_24_13_switchboards.pdf p.1 requires: "Supplier shall provide 8 hours of on-site owner training.". Your proposal does not clearly address this. Please confirm compliance in writing.
4. Your proposal excludes field acceptance testing (bid_alderbank.pdf p.1: "NETA acceptance testing by others."). The specification requires it (spec_26_24_13_switchboards.pdf p.1: "Supplier shall include field acceptance testing per ANSI/NETA ATS."). Please provide a price to include it.
5. Your proposal excludes freight to jobsite (bid_alderbank.pdf p.1: "Prices are FOB factory; freight to jobsite by others."). The specification requires it (spec_26_24_13_switchboards.pdf p.1: "Pricing shall be FOB jobsite with freight included."). Please provide a price to include it.
6. Your proposal does not mention spare parts. The specification requires it (spec_26_24_13_switchboards.pdf p.1: "Supplier shall furnish one spare trip unit of each type and size."). Please confirm it is included, or provide a price.
7. Your proposal excludes manufacturer start-up and commissioning (bid_alderbank.pdf p.1: "Start-up services are not included and can be quoted separately."). The specification requires it (spec_26_24_13_switchboards.pdf p.1: "Supplier shall include manufacturer start-up and commissioning by a factory-trained service engineer."). Please provide a price to include it.
8. Your pricing is valid for 15 days (bid_alderbank.pdf p.1: "Pricing is valid for 15 days from the date of this proposal."). Please extend price validity to at least 30 days to allow for award.
9. Your proposal includes an escalation clause (bid_alderbank.pdf p.1: "Copper and steel price adjustment will be applied at time of release for manufacture."). Please provide a firm price or a capped escalation.
10. Your quoted lead time (bid_alderbank.pdf p.1: "Lead time: 30-34 weeks after approval of submittals.") puts delivery between 2027-08-10 and 2027-09-07, against a required on-site date of 2027-08-16. Please confirm whether an earlier factory slot or expedite option is available, and at what cost.

Please reply within 3 business days.

Regards,
Procurement team
```

**To: Brightwater Power Equipment** - Clarification request - LOW-VOLTAGE SWITCHBOARDS - Brightwater Power Equipment
```
Dear Brightwater Power Equipment team,

Thank you for your proposal for LOW-VOLTAGE SWITCHBOARDS. Before we can complete our evaluation, please clarify the following:

1. Spec spec_26_24_13_switchboards.pdf p.1 requires: "Supplier shall provide 8 hours of on-site owner training.". Your proposal does not clearly address this. Please confirm compliance in writing.

Please reply within 3 business days.

Regards,
Procurement team
```

**To: Coldspring Switchgear Co. (fictional)** - Clarification request - LOW-VOLTAGE SWITCHBOARDS - Coldspring Switchgear Co. (fictional)
```
Dear Coldspring Switchgear Co. (fictional) team,

Thank you for your proposal for LOW-VOLTAGE SWITCHBOARDS. Before we can complete our evaluation, please clarify the following:

1. Your proposal states "Bus: tin-plated aluminum (standard construction).", but the manufacturer datasheet for the quoted equipment states "Standard bus material: aluminum, tin-plated.". Spec spec_26_24_13_switchboards.pdf p.1 requires: "Bus bars shall be copper, silver-plated. Aluminum bus is not acceptable.". Please confirm the rating of the equipment you are offering and provide certified test data.
2. Your proposal offers 4 hours of on-site owner training (bid_coldspring.pdf p.1: "Owner training: 4 hours on site, included"). Spec spec_26_24_13_switchboards.pdf p.1 requires: "Supplier shall provide 8 hours of on-site owner training.". Please confirm whether you can provide a compliant product and any price/lead-time impact.
3. Your proposal does not mention field acceptance testing. The specification requires it (spec_26_24_13_switchboards.pdf p.1: "Supplier shall include field acceptance testing per ANSI/NETA ATS."). Please confirm it is included, or provide a price.
4. Your quoted lead time (bid_coldspring.pdf p.1: "Lead time: 38-42 weeks after receipt of order.") puts delivery between 2027-09-07 and 2027-10-05, against a required on-site date of 2027-08-16. Please confirm whether an earlier factory slot or expedite option is available, and at what cost.

Please reply within 3 business days.

Regards,
Procurement team
```

## Run
- models: gemini-3.5-flash-lite; LLM calls: 10 (7 cached)
- tokens in/out: 18,678 / 16,051; est. cost $0.008; wall time 203.4s
- claims dropped because their quote was not found in the source: 0
- findings routed to human review: 2
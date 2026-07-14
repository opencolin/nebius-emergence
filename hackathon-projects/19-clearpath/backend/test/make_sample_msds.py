"""Generate a sample battery-spec / MSDS PDF fixture for testing /ingest-msds.

Test tooling only (uses fpdf2, a dev-only dep). Writes test/sample_msds.pdf.
"""
from fpdf import FPDF

LINES = [
    "MATERIAL SAFETY DATA SHEET (MSDS)",
    "Product: Lithium-Ion Rechargeable Battery Pack  -  Model LP-2600",
    "Manufacturer: Meridian Cell Technologies",
    "",
    "Section 1 - Product / Battery Identification",
    "Cell chemistry: Lithium-ion (Li-ion)",
    "Nominal voltage: 3.7 V",
    "Rated capacity: 2600 mAh per cell",
    "Energy content: 9.62 Wh per cell",
    "Number of cells: 4 cells (2S2P configuration)",
    "Configuration: Installed in equipment (pack integrated into host device)",
    "",
    "Section 9 - Physical and Chemical Properties",
    "Form factor: 18650 cylindrical cell",
    "Net weight: 47 g per cell",
    "",
    "Section 14 - Transport Information",
    "UN number: UN3481",
    "Proper shipping name: Lithium ion batteries contained in equipment",
    "Packing instruction: PI967, Section II",
    "UN38.3 Test Summary: PASSED (UN Manual of Tests and Criteria, Part III, sub-section 38.3)",
    "Lithium battery mark: required",
    "",
    "Section 15 - Regulatory Information",
    "Complies with IATA DGR and ICAO Technical Instructions for air transport.",
]


def main() -> None:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    for line in LINES:
        if not line.strip():
            pdf.ln(4)
            continue
        if line.startswith("Section") or line.startswith("MATERIAL"):
            pdf.set_font("Helvetica", style="B", size=12)
        else:
            pdf.set_font("Helvetica", size=11)
        pdf.multi_cell(0, 7, line, new_x="LMARGIN", new_y="NEXT")
    out = __file__.rsplit("/", 1)[0] + "/sample_msds.pdf"
    pdf.output(out)
    print("wrote", out)


if __name__ == "__main__":
    main()

from fpdf import FPDF

def fmt_money(minor, currency):
    val = (minor or 0) / 100.0
    return f"{currency} {val:,.2f}"

def build_quote_pdf(ws, quote, items):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, str(ws["name"])[:60], ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Quote: {quote['slug']}  |  Status: {quote['status'].upper()}", ln=True)
    pdf.cell(0, 6, f"Client: {quote['client_name']}  |  Phone: {quote['client_phone'] or '-'}", ln=True)
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(95, 8, "Description", border=1)
    pdf.cell(25, 8, "Qty", border=1, align="C")
    pdf.cell(35, 8, "Unit", border=1, align="R")
    pdf.cell(35, 8, "Total", border=1, align="R", ln=True)

    pdf.set_font("Helvetica", "", 10)
    for it in items:
        line_total = it["qty"] * it["unit_price_minor"]
        pdf.cell(95, 8, str(it["description"])[:45], border=1)
        pdf.cell(25, 8, str(it["qty"]), border=1, align="C")
        pdf.cell(35, 8, fmt_money(it["unit_price_minor"], quote["currency"]), border=1, align="R")
        pdf.cell(35, 8, fmt_money(line_total, quote["currency"]), border=1, align="R", ln=True)

    pdf.ln(4)
    pdf.cell(0, 6, f"Subtotal: {fmt_money(quote['subtotal_minor'], quote['currency'])}", ln=True, align="R")
    pdf.cell(0, 6, f"{ws['tax_label']}: {fmt_money(quote['tax_minor'], quote['currency'])}", ln=True, align="R")
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, f"TOTAL: {fmt_money(quote['total_minor'], quote['currency'])}", ln=True, align="R")

    if quote["notes"]:
        pdf.ln(4)
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, f"Notes: {quote['notes']}")

    out = pdf.output(dest="S")
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin1")

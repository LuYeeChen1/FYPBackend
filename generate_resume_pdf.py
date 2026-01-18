from fpdf import FPDF

def generate_resume_pdf(portfolio_data):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)

    # Header
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(200, 10, txt="Resume", ln=True, align='C')
    pdf.ln(10)

    # Basic info
    pdf.set_font("Arial", size=12)
    labels = [
        "Full Name", "Email", "Education", "Experience", "Skills",
        "Industry Preferences", "Remarks", "Availability"
    ]
    for i, column in enumerate(portfolio_data):
        label = labels[i] if i < len(labels) else f"Field {i+1}"
        value = str(column) if column else "N/A"
        pdf.multi_cell(0, 10, txt=f"{label}: {value}")

    return pdf

import os
from datetime import datetime
from typing import Tuple

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, Frame, Table, TableStyle, Spacer

from ...common.schemas import Job

# Optional: reuse costing helpers for a better breakdown (not required, but nice)
try:
    from ..costing.cost import _load_cfg, _material_cost_usd, _machining_cost_from_time
except Exception:
    _load_cfg = _material_cost_usd = _machining_cost_from_time = None

QUOTES_DIR = os.environ.get("VFASS_QUOTES_DIR", "quotes")
os.makedirs(QUOTES_DIR, exist_ok=True)

def _route_arrow(seq):
    # "casting → machining → qa"
    return " \u2192 ".join(step.capitalize() for step in seq)

def _mk_table(data, col_widths=None):
    t = Table(data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F5F5")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD")),
        ("BOX", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t

def _cost_breakdown_rows(job: Job) -> Tuple[list, float, float]:
    """
    Returns (rows, material_usd, machining_usd).
    Falls back gracefully if costing helpers aren't available.
    """
    material_usd = machining_usd = None
    if job.part and job.route and job.sim:
        if _load_cfg and _material_cost_usd and _machining_cost_from_time:
            cfg = _load_cfg("config/costing.yaml")
            try:
                material_usd = round(_material_cost_usd(job.part, cfg), 2)
            except Exception:
                material_usd = None
            try:
                machining_usd = round(_machining_cost_from_time(job.route, job.sim, cfg), 2)
            except Exception:
                machining_usd = None

    rows = [["Cost Component", "Amount (USD)"]]
    if material_usd is not None:
        rows.append(["Material (stock billet est.)", f"${material_usd:,.2f}"])
    if machining_usd is not None:
        rows.append(["Machining (geometry-driven time)", f"${machining_usd:,.2f}"])
    rows.append(["Overhead + Other", "Included in total"])
    rows.append(["Quoted Price (before tax/shipping)", f"${job.quote.price_usd:,.2f}"])
    return rows, material_usd or 0.0, machining_usd or 0.0

def generate_quote_pdf(job: Job) -> str:
    """
    Render a one-page quote PDF for a completed job.
    Returns the file path.
    """
    if not job or not job.part or not job.quote:
        raise ValueError("Job is incomplete; cannot generate PDF.")

    # Compute helpers
    bbox = job.part.bbox_mm or [0, 0, 0]
    fill_ratio = 0.0
    if (job.part.block_volume_mm3 or 0) > 0:
        fill_ratio = (job.part.part_volume_mm3 or 0) / job.part.block_volume_mm3

    route_text = _route_arrow(job.route.process_sequence) if job.route else "N/A"

    filename = f"quote_{job.job_id}.pdf"
    filepath = os.path.join(QUOTES_DIR, filename)

    # Build PDF
    c = canvas.Canvas(filepath, pagesize=LETTER)
    width, height = LETTER
    margin = 0.75 * inch
    content_width = width - 2 * margin
    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    normal.leading = 14
    h1 = styles["Heading1"]
    h1.fontSize = 18
    h1.leading = 22
    h2 = styles["Heading2"]
    h2.fontSize = 13
    h2.leading = 18

    # Header
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(margin, height - margin, "Seawright — Liberty OS VFaaS Quote")
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#666666"))
    c.drawRightString(width - margin, height - margin, datetime.now().strftime("%Y-%m-%d %H:%M"))
    c.line(margin, height - margin - 6, width - margin, height - margin - 6)

    # Flowable content
    elems = []

    # Summary
    elems.append(Paragraph("<b>Part Summary</b>", h2))
    elems.append(Spacer(1, 4))
    summary_rows = [
        ["Job ID", job.job_id],
        ["Part ID", job.part.part_id],
        ["Material", job.part.material],
        ["Bounding Box (mm)", f"{bbox[0]:.1f} × {bbox[1]:.1f} × {bbox[2]:.1f}"],
        ["Stock Block (mm)", " × ".join(str(int(x)) for x in (job.part.block_dims_mm or [])) if job.part.block_dims_mm else "N/A"],
        ["Fill Ratio", f"{fill_ratio:.3f}"],
        ["Mass (est.)", f"{job.part.mass_est_kg:.3f} kg"],
        ["Process Route", route_text],
        ["Lead Time", f"P50 {job.quote.p50_days} days | P90 {job.quote.p90_days} days"],
        ["Quoted Price", f"${job.quote.price_usd:,.2f}"],
    ]
    elems.append(_mk_table(summary_rows, col_widths=[1.9*inch, content_width - 1.9*inch]))
    elems.append(Spacer(1, 10))

    # DFM
    elems.append(Paragraph("<b>DFM Findings</b>", h2))
    dfm_rows = [["Severity", "Message"]]
    if job.dfm and job.dfm.issues:
        for i in job.dfm.issues:
            dfm_rows.append([i.severity.capitalize(), i.message or i.code])
    else:
        dfm_rows.append(["—", "No issues flagged by DFM rules."])
    elems.append(_mk_table(dfm_rows, col_widths=[1.2*inch, content_width - 1.2*inch]))
    elems.append(Spacer(1, 10))

    # Cost breakdown
    elems.append(Paragraph("<b>Cost Breakdown</b>", h2))
    rows, _, _ = _cost_breakdown_rows(job)
    elems.append(_mk_table(rows, col_widths=[2.8*inch, content_width - 2.8*inch]))
    elems.append(Spacer(1, 10))

    # Assumptions / Notes
    elems.append(Paragraph("<b>Assumptions</b>", h2))
    assumptions = (job.costlead.assumptions if job.costlead else []) or []
    assump_text = "<br/>".join(f"• {a}" for a in assumptions) or "• Standard shop assumptions."
    elems.append(Paragraph(assump_text, normal))

    # Footer
    footer = (
        "This document is autogenerated by Liberty OS VFaaS. "
        "Pricing excludes tax & shipping and is valid for 30 days unless otherwise stated."
    )
    elems.append(Spacer(1, 6))
    elems.append(Paragraph(footer, styles["Italic"]))

    # Draw into a frame
    frame = Frame(margin, margin, content_width, height - 2*margin - 22, showBoundary=0)
    frame.addFromList(elems, c)

    c.showPage()
    c.save()
    return filepath

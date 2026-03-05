import os
from datetime import datetime
from typing import Tuple, List, Dict, Any, Optional

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Paragraph,
    Table,
    TableStyle,
    Spacer,
    SimpleDocTemplate,
)

from ...common.schemas import Job

ENGINE_VERSION = "LibertyOS VFaaS v0.0.1-preview"


QUOTES_DIR = os.environ.get("VFASS_QUOTES_DIR", "quotes")
os.makedirs(QUOTES_DIR, exist_ok=True)


def _mk_table(data, col_widths: Optional[List[float]] = None) -> Table:
    """Create a nicely styled table."""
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


def _format_criteria(criteria: dict) -> str:
    """Render acceptance_criteria dict as a human-readable string for PDF."""
    parts = []
    for k, v in criteria.items():
        if k == "requirement":
            continue
        label = k.replace("_", " ").title()
        parts.append(f"{label}: {v}")
    req = criteria.get("requirement")
    if req:
        parts.append(req)
    return "; ".join(parts) if parts else "Per specification"


def _cost_breakdown_rows(job: Job) -> Tuple[List[List[str]], float, float]:
    """
    Return rows for the Cost Breakdown table.
    We only show the total price explicitly; the internal split is not yet exposed.
    """
    material_usd = None
    machining_usd = None

    rows: List[List[str]] = [
        ["Cost Component", "Amount (USD)"],
        ["Material (stock billet est.)", "see internal model"],
        ["Machining (geometry-driven time)", "see internal model"],
        ["Overhead + Other", "Included in total"],
        ["Quoted Price (before tax/shipping)", f"${job.quote.price_usd:,.2f}"],
    ]
    return rows, material_usd or 0.0, machining_usd or 0.0

def _build_narrative(job: Job) -> str:
    """
    Build a short narrative summary for the quote PDF.
    Keeps things high-level and robust even if some fields are missing.
    """
    part = job.part
    route = job.route
    quote = job.quote

    # Basic geometry
    bbox = part.bbox_mm or [0.0, 0.0, 0.0]
    length = bbox[0] if len(bbox) > 0 else 0.0
    width = bbox[1] if len(bbox) > 1 else 0.0
    height = bbox[2] if len(bbox) > 2 else 0.0

    mass = float(part.mass_est_kg or 0.0)

    fill_ratio = 0.0
    if (part.block_volume_mm3 or 0) > 0:
        fill_ratio = (part.part_volume_mm3 or 0) / part.block_volume_mm3

    # Feature complexity (holes only for now)
    holes = [f for f in (part.features or []) if f.type == "hole"]
    hole_count = len(holes)

    # Routes
    actual_route = "N/A"
    rec_route = None
    if route:
        if route.process_sequence:
            actual_route = " → ".join(step.capitalize() for step in route.process_sequence)
        if getattr(route, "recommended_sequence", None):
            rec = route.recommended_sequence or []
            if rec:
                rec_route = " → ".join(step.capitalize() for step in rec)

    # Lead times
    p50 = getattr(quote, "p50_days", None)
    p90 = getattr(quote, "p90_days", None)

    # Price
    price = getattr(quote, "price_usd", None)

    # Build sentences
    s_parts = []

    # Sentence 1: basic descriptor
    s1 = (
        f"LibertyOS has generated a preliminary assessment for this Al6061 part "
        f"measuring approximately {length:.1f} × {width:.1f} × {height:.1f} mm "
        f"with an estimated mass of {mass:.1f} kg."
    )
    s_parts.append(s1)

    # Sentence 2: material removal + features
    if fill_ratio > 0:
        s2 = (
            f" The current stock block yields a fill ratio of about {fill_ratio:.3f}, "
            f"which indicates significant material removal from the billet."
        )
    else:
        s2 = " The current stock configuration suggests significant material removal from the billet."
    if hole_count > 0:
        s2 += f" The geometry includes roughly {hole_count} hole features, increasing setup and machining complexity."
    s_parts.append(s2)

    # Sentence 3: route recommendation vs actual
    if rec_route and rec_route != actual_route:
        s3 = (
            f" Based on size, mass, and material removal, LibertyOS recommends a process route of {rec_route}, "
            f"but this quote is issued for the {actual_route} route from billet stock to reflect current capabilities."
        )
    else:
        s3 = f" The quoted process route for this part is {actual_route}."
    s_parts.append(s3)

    # Sentence 4: lead time and price
    if p50 is not None and p90 is not None and price is not None:
        s4 = (
            f" The estimated lead time is approximately P50 {p50:.1f} days and P90 {p90:.1f} days, "
            f"with a quoted price of ${price:,.2f} before tax and shipping."
        )
        s_parts.append(s4)

    # Join with spaces; Paragraph will handle wrapping.
    narrative = " ".join(s_parts)
    return narrative


def generate_quote_pdf(job: Job) -> str:
    """
    Render a multi-page-capable quote PDF for a completed job.
    Returns the file path.
    """
    if not job or not job.part or not job.quote:
        raise ValueError("Job is incomplete; cannot generate PDF.")

    # ---------- Derived metrics ----------
    bbox = job.part.bbox_mm or [0.0, 0.0, 0.0]
    fill_ratio = 0.0
    if (job.part.block_volume_mm3 or 0) > 0:
        fill_ratio = (job.part.part_volume_mm3 or 0) / job.part.block_volume_mm3

    # Actual & recommended routes
    actual_route = "N/A"
    rec_route = "N/A"
    if job.route:
        seq = job.route.process_sequence or []
        actual_route = " → ".join(step.capitalize() for step in seq) if seq else "N/A"
        rseq = getattr(job.route, "recommended_sequence", None)
        if rseq:
            rec_route = " → ".join(step.capitalize() for step in rseq)
        else:
            rec_route = actual_route

    # ---------- File & document ----------
    filename = f"quote_{job.job_id}.pdf"
    filepath = os.path.join(QUOTES_DIR, filename)

    # Margins: topMargin includes space for header.
    left_margin = right_margin = 0.75 * inch
    top_margin = 2.0 * inch   # leaves room for logo + title + divider
    bottom_margin = 0.75 * inch

    doc = SimpleDocTemplate(
        filepath,
        pagesize=LETTER,
        leftMargin=left_margin,
        rightMargin=right_margin,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
    )

    styles = getSampleStyleSheet()
    normal = styles["BodyText"]
    normal.leading = 14
    h2 = styles["Heading2"]
    h2.fontSize = 13
    h2.leading = 18

    # ---------- Build flowables ----------
    elems: List[Any] = []

    # Part Summary
    elems.append(Paragraph("<b>Part Summary</b>", h2))
    elems.append(Spacer(1, 6))

    if job.part.block_dims_mm:
        stock_str = " × ".join(str(int(x)) for x in job.part.block_dims_mm)
    else:
        stock_str = "N/A"

    summary_rows: List[List[str]] = [
        ["Job ID", job.job_id],
        ["Part ID", job.part.part_id],
        ["Material", job.part.material],
        ["Bounding Box (mm)", f"{bbox[0]:.1f} × {bbox[1]:.1f} × {bbox[2]:.1f}"],
        ["Stock Block (mm)", stock_str],
        ["Fill Ratio", f"{fill_ratio:.3f}"],
        ["Mass (est.)", f"{job.part.mass_est_kg:.3f} kg"],
        ["Process Recommendation", rec_route],
        ["Quoted Route", actual_route],
        ["Lead Time", f"P50 {job.quote.p50_days} days | P90 {job.quote.p90_days} days"],
        ["Quoted Price", f"${job.quote.price_usd:,.2f}"],
    ]
    elems.append(_mk_table(summary_rows, col_widths=[2.1 * inch, doc.width - 2.1 * inch]))
    elems.append(Spacer(1, 10))

    # Narrative Summary
    narrative = _build_narrative(job)
    elems.append(Paragraph("<b>Narrative Summary</b>", h2))
    elems.append(Spacer(1, 4))
    elems.append(Paragraph(narrative, normal))
    elems.append(Spacer(1, 10))

    # DFM Findings
    elems.append(Paragraph("<b>DFM Findings</b>", h2))
    elems.append(Spacer(1, 4))

    dfm_rows: List[List[str]] = [["Severity", "Message"]]
    if job.dfm and job.dfm.issues:
        for i in job.dfm.issues:
            msg = i.message or i.code
            sev = (i.severity or "").strip().capitalize()
            dfm_rows.append([sev if sev else "—", msg])
    else:
        dfm_rows.append(["—", "No issues flagged by DFM rules."])

    # Build a table and apply severity-based coloring to the first column
    dfm_table = Table(dfm_rows, colWidths=[1.4 * inch, doc.width - 1.4 * inch])

    base_style = TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F5F5")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD")),
        ("BOX", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
    ])

    # Apply per-row severity colors in first column
    for row_idx in range(1, len(dfm_rows)):
        sev_text = (dfm_rows[row_idx][0] or "").lower()
        if "high" in sev_text:
            bg = colors.HexColor("#fbe9e7")   # light red-ish
            fg = colors.HexColor("#c62828")   # strong red text
        elif "medium" in sev_text:
            bg = colors.HexColor("#fff3e0")   # light orange
            fg = colors.HexColor("#ef6c00")   # orange text
        elif "low" in sev_text:
            bg = colors.HexColor("#e8f5e9")   # light green
            fg = colors.HexColor("#2e7d32")   # green text
        else:
            bg = colors.white
            fg = colors.black

        base_style.add("BACKGROUND", (0, row_idx), (0, row_idx), bg)
        base_style.add("TEXTCOLOR", (0, row_idx), (0, row_idx), fg)

    dfm_table.setStyle(base_style)
    elems.append(dfm_table)
    elems.append(Spacer(1, 10))

    # Cost Breakdown
    elems.append(Paragraph("<b>Cost Breakdown</b>", h2))
    elems.append(Spacer(1, 4))
    rows, _, _ = _cost_breakdown_rows(job)
    elems.append(_mk_table(rows, col_widths=[2.8 * inch, doc.width - 2.8 * inch]))
    elems.append(Spacer(1, 10))

    # Inspection Requirements
    if job.inspection and job.inspection.tests:
        elems.append(Paragraph("<b>Inspection Requirements</b>", h2))
        elems.append(Spacer(1, 4))
        insp_rows: List[List[str]] = [["Test", "Acceptance Criteria", "Est. Time"]]
        for t in job.inspection.tests:
            criteria_str = _format_criteria(t.acceptance_criteria)
            desc = t.description or t.test_type.replace("_", " ").title()
            insp_rows.append([desc, criteria_str, f"{t.est_time_hr:.2f} hr"])
        insp_rows.append(["Total Inspection Time", "", f"{job.inspection.total_est_time_hr:.2f} hr"])
        col_w_test = 2.0 * inch
        col_w_time = 1.0 * inch
        col_w_criteria = doc.width - col_w_test - col_w_time
        elems.append(_mk_table(insp_rows, col_widths=[col_w_test, col_w_criteria, col_w_time]))
        elems.append(Spacer(1, 6))
        if job.inspection.notes:
            notes_text = "<br/>".join(f"• {n}" for n in job.inspection.notes)
            elems.append(Paragraph(notes_text, normal))
        elems.append(Spacer(1, 10))

    # Assumptions
    elems.append(Paragraph("<b>Assumptions</b>", h2))
    elems.append(Spacer(1, 4))
    assumptions = (job.costlead.assumptions if job.costlead else []) or []
    assump_text = "<br/>".join(f"• {a}" for a in assumptions) or "• Standard shop assumptions."
    elems.append(Paragraph(assump_text, normal))
    elems.append(Spacer(1, 10))

    # Footer
    footer = (
        f"This document is autogenerated by Liberty OS VFaaS. "
        f"Pricing excludes tax & shipping and is valid for {job.quote.validity_days} days "
        f"unless otherwise stated."
    )
    elems.append(Paragraph(footer, styles["Italic"]))

    # Technical footer: engine version + job ID
    tech_footer = (
        f"<font size='7' color='#777777'>"
        f"{ENGINE_VERSION} • Job ID: {job.job_id}"
        f"</font>"
    )
    elems.append(Spacer(1, 4))
    elems.append(Paragraph(tech_footer, styles["Normal"]))

    # ---------- Header drawing function (logo + title + date + divider) ----------
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    logo_path = os.path.join(project_root, "assets", "seawright.png")

    def _header(canvas, doc_):
        """Draw logo + 'Preliminary Assessment' + date + divider above the body."""
        canvas.saveState()
        width, height = doc_.pagesize

        # Body top (where flowables start)
        body_top_y = height - doc_.topMargin

        # Start header just above the body area
        # We'll draw the divider slightly above body_top_y, then title, then logo above that.
        y_div = body_top_y + 6  # divider just above body
        y_title = y_div + 20    # title above divider
        y_logo_bottom = y_title + 24  # logo bottom above title
        max_header_y = height - 0.5 * inch  # don't go into printer margin

        # Draw logo if available (keeping it within the page)
        if os.path.exists(logo_path):
            try:
                from PIL import Image
                desired_width = 120.0
                img = Image.open(logo_path)
                w, h = img.size
                scale = desired_width / float(w) if w else 1.0
                logo_w = desired_width
                logo_h = h * scale if h else 60.0

                # Clamp logo position so it doesn't exceed top of page
                logo_h = min(logo_h, max_header_y - y_logo_bottom)
                if logo_h < 0:
                    logo_h = 0

                canvas.drawImage(
                    logo_path,
                    (width - logo_w) / 2.0,
                    y_logo_bottom,
                    width=logo_w,
                    height=logo_h,
                    mask="auto",
                )
            except Exception:
                # skip logo on any error
                pass

        # Title: Preliminary Assessment (centered)
        title = "Preliminary Assessment"
        canvas.setFont("Helvetica-Bold", 18)
        canvas.setFillColor(colors.black)
        title_width = canvas.stringWidth(title, "Helvetica-Bold", 18)
        canvas.drawString((width - title_width) / 2.0, y_title, title)

        # Date/time (top-right)
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawRightString(
            width - doc_.rightMargin,
            height - 0.6 * inch,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

        # Divider line just above the body
        canvas.setStrokeColor(colors.HexColor("#DDDDDD"))
        canvas.setLineWidth(0.7)
        canvas.line(doc_.leftMargin, y_div, width - doc_.rightMargin, y_div)

        canvas.restoreState()

    # ---------- Build the document with automatic pagination + header ----------
    doc.build(elems, onFirstPage=_header, onLaterPages=_header)

    return filepath


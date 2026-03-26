"""
Generates a PDF vessel manifest using ReportLab.
Returns raw bytes ready to stream as a download.
"""
from datetime import datetime, timezone
from io import BytesIO
from typing import Optional

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT


BRAND_BLUE = colors.HexColor("#1A3A5C")
ACCENT_BLUE = colors.HexColor("#2E75B6")
LIGHT_BLUE = colors.HexColor("#D5E8F0")


def generate_manifest_pdf(vessel, position: Optional[object]) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Title", parent=styles["Heading1"],
        fontSize=18, textColor=BRAND_BLUE, alignment=TA_CENTER, spaceAfter=4
    )
    subtitle_style = ParagraphStyle(
        "Subtitle", parent=styles["Normal"],
        fontSize=10, textColor=ACCENT_BLUE, alignment=TA_CENTER, spaceAfter=12
    )
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"],
        fontSize=12, textColor=BRAND_BLUE, spaceBefore=14, spaceAfter=6
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"],
        fontSize=9, textColor=colors.HexColor("#333333")
    )

    elements = []

    # Header
    elements.append(Paragraph("VESSEL MANIFEST", title_style))
    elements.append(Paragraph("Maritime Vessel Tracking Platform", subtitle_style))
    elements.append(HRFlowable(width="100%", thickness=2, color=ACCENT_BLUE))
    elements.append(Spacer(1, 8 * mm))

    # Vessel details table
    elements.append(Paragraph("Vessel Particulars", section_style))
    vessel_data = [
        ["MMSI", vessel.mmsi or "—"],
        ["IMO Number", vessel.imo or "—"],
        ["Vessel Name", vessel.name or "—"],
        ["Vessel Type", vessel.vessel_type or "—"],
        ["Flag State", vessel.flag_state or "—"],
        ["Call Sign", vessel.callsign or "—"],
        ["Length (LOA)", f"{vessel.length_loa} m" if vessel.length_loa else "—"],
        ["Breadth", f"{vessel.breadth} m" if vessel.breadth else "—"],
        ["Verification Status", vessel.verification_status.upper()],
        ["Verified At", vessel.verified_at.strftime("%Y-%m-%d %H:%M UTC") if vessel.verified_at else "—"],
    ]

    vessel_table = Table(vessel_data, colWidths=[55 * mm, 110 * mm])
    vessel_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
        ("TEXTCOLOR", (0, 0), (0, -1), BRAND_BLUE),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(vessel_table)
    elements.append(Spacer(1, 6 * mm))

    # Last known position
    elements.append(Paragraph("Last Known Position", section_style))
    if position and position.lat is not None:
        pos_data = [
            ["Latitude", f"{position.lat:.6f}°"],
            ["Longitude", f"{position.lon:.6f}°"],
            ["Heading", f"{position.heading}°" if position.heading is not None else "—"],
            ["Speed Over Ground", f"{position.speed} kn" if position.speed is not None else "—"],
            ["Timestamp (UTC)", position.timestamp or "—"],
        ]
    else:
        pos_data = [["Status", "No position data available"]]

    pos_table = Table(pos_data, colWidths=[55 * mm, 110 * mm])
    pos_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
        ("TEXTCOLOR", (0, 0), (0, -1), BRAND_BLUE),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    elements.append(pos_table)
    elements.append(Spacer(1, 10 * mm))

    # Footer disclaimer
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CCCCCC")))
    elements.append(Spacer(1, 3 * mm))
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    elements.append(Paragraph(
        f"Generated: {generated_at} — This manifest is for informational purposes only. "
        "Position data sourced from AISStream. Verify critical data with official sources.",
        ParagraphStyle("Footer", parent=styles["Normal"], fontSize=7, textColor=colors.grey, alignment=TA_CENTER)
    ))

    doc.build(elements)
    return buffer.getvalue()

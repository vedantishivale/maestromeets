from io import BytesIO
import os
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics


def _status_color(status):
    if 'Low' in status:
        return colors.HexColor('#1E90FF')  # blue
    if 'High' in status:
        return colors.HexColor('#FF4F4F')  # red
    if 'Borderline' in status:
        return colors.HexColor('#FFA500')  # orange
    return colors.HexColor('#3CB371')  # green


def _draw_toc(c, width, height, margin):
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, height - margin, 'Table of Contents')
    c.setFont('Helvetica', 12)
    toc_items = [
        ('Summary', 2),
        ('Risk Insights', 3),
        ('Parameter Details', 4),
    ]
    y = height - margin - 30
    for title, page in toc_items:
        c.drawString(margin + 10, y, f'{title} .......................................... {page}')
        y -= 18


def _wrap_text_to_width(text: str, font_name: str, font_size: int, max_width: float) -> list[str]:
    """
    Word-wrap a paragraph so rendered width fits inside max_width.
    Uses ReportLab's stringWidth for accurate wrapping.
    """
    text = (text or "").replace("\r", "\n").strip()
    if not text:
        return []

    # Keep explicit newlines as paragraph breaks.
    paragraphs = text.split("\n")
    lines: list[str] = []
    for para in paragraphs:
        words = para.split()
        if not words:
            lines.append("")
            continue

        line = ""
        for w in words:
            test = (line + " " + w).strip()
            if pdfmetrics.stringWidth(test, font_name, font_size) <= max_width:
                line = test
            else:
                if line:
                    lines.append(line)
                line = w
        if line:
            lines.append(line)
    return lines


def _draw_wrapped_paragraph(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_width: float,
    font_name: str,
    font_size: int,
    leading: int,
    color: colors.Color = colors.black,
) -> float:
    """Draw wrapped text and return the new y position (downwards)."""
    c.setFillColor(color)
    lines = _wrap_text_to_width(text, font_name, font_size, max_width)
    c.setFont(font_name, font_size)
    for line in lines:
        c.drawString(x, y, line)
        y -= leading
    c.setFillColor(colors.black)
    return y


def _draw_wrapped_paragraph_with_page_breaks(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_width: float,
    font_name: str,
    font_size: int,
    leading: int,
    color: colors.Color,
    page_height: float,
    page_margin: float,
) -> float:
    """Draw wrapped text, automatically creating new pages when reaching the bottom."""
    c.setFillColor(color)
    lines = _wrap_text_to_width(text, font_name, font_size, max_width)
    c.setFont(font_name, font_size)
    for line in lines:
        if y < page_margin + leading:
            c.showPage()
            y = page_height - page_margin
            c.setFont(font_name, font_size)
            c.setFillColor(color)
        c.drawString(x, y, line)
        y -= leading
    c.setFillColor(colors.black)
    return y


def _generate_chart_images(report):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return []

    try:
        parameters = report.get('parameters', [])
        if not parameters:
            return []

        names = [p['name'] for p in parameters]
        values = [float(p['value']) for p in parameters]
        statuses = [p['status'] for p in parameters]

        # Bar chart of parameter values
        fig, ax = plt.subplots(figsize=(8, 3))
        bar_colors = []
        for st in statuses:
            if 'Low' in st:
                bar_colors.append('#1E90FF')
            elif 'High' in st:
                bar_colors.append('#FF4F4F')
            elif 'Borderline' in st:
                bar_colors.append('#FFA500')
            else:
                bar_colors.append('#3CB371')

        ax.barh(names, values, color=bar_colors)
        ax.set_xlabel('Value')
        ax.set_title('Parameter Values Overview')
        ax.grid(axis='x', alpha=0.3)
        fig.tight_layout()

        buf1 = BytesIO()
        fig.savefig(buf1, format='png', dpi=100)
        plt.close(fig)

        # Pie chart for status distribution
        from collections import Counter
        counts = Counter([
            'Normal' if 'Normal' in st else
            'Borderline' if 'Borderline' in st else
            'High' if 'High' in st else
            'Low'
            for st in statuses
        ])

        fig, ax = plt.subplots(figsize=(4, 4))
        labels = list(counts.keys())
        sizes = [counts[l] for l in labels]
        colors_map = [
            '#3CB371' if l == 'Normal' else
            '#FFA500' if l == 'Borderline' else
            '#FF4F4F' if l == 'High' else
            '#1E90FF'
            for l in labels
        ]
        ax.pie(sizes, labels=labels, autopct='%1.1f%%', colors=colors_map, startangle=140)
        ax.set_title('Status Distribution')
        ax.axis('equal')

        buf2 = BytesIO()
        fig.savefig(buf2, format='png', dpi=100)
        plt.close(fig)

        return [buf1.getvalue(), buf2.getvalue()]
    except Exception:
        # If charts fail for any reason, still generate the PDF without charts.
        return []


def generate_report_pdf(report: dict) -> bytes:
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margin = 0.6 * inch
    line_height = 14
    text_leading = 14

    # Cover page
    c.setFont('Helvetica-Bold', 24)
    c.drawCentredString(width / 2, height - 1.2 * inch, 'MedInsight AI')
    c.setFont('Helvetica', 14)
    c.drawCentredString(width / 2, height - 1.7 * inch, 'Simplified Medical Report')

    c.setFont('Helvetica', 11)
    c.drawString(margin, height - 2.4 * inch, f"Report ID: {report.get('id', 'N/A')}")
    c.drawString(margin, height - 2.6 * inch, f"Filename: {report.get('filename', 'N/A')}")
    c.drawString(margin, height - 2.8 * inch, f"Generated on: {report.get('timestamp', 'N/A')}")
    c.setFont('Helvetica-Oblique', 9)
    c.drawString(margin, height - 3.2 * inch, 'This report provides a simplified summary and actionable insights for your lab results.')
    c.showPage()

    # Contents page (simple)
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Contents')
    y -= line_height * 1.6
    c.setFont('Helvetica', 11)
    c.drawString(margin, y, '1. Body Highlight Snapshot')
    y -= line_height
    c.drawString(margin, y, '2. Summary')
    y -= line_height
    c.drawString(margin, y, '3. Abnormal Results')
    y -= line_height
    c.drawString(margin, y, '4. Clinician Summary (overview)')
    y -= line_height
    c.drawString(margin, y, '5. Important Note')
    c.showPage()

    # Body image page (after contents) - full dedicated page with left/right labels
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Body Highlight Snapshot')
    y -= line_height * 1.0

    image_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        'frontend',
        'static',
        'human_body.png',
    )
    # Centered body image box (full page focus; vertically centered)
    img_w = 2.25 * inch
    img_h = 6.85 * inch
    img_x = (width - img_w) / 2
    img_y = (height - img_h) / 2

    if os.path.exists(image_path):
        try:
            img = ImageReader(image_path)
            c.drawImage(img, img_x, img_y, width=img_w, height=img_h, preserveAspectRatio=True, mask='auto')
        except Exception:
            c.setFont('Helvetica-Oblique', 9)
            c.drawString(margin, y - 12, 'Body image could not be rendered.')
    else:
        c.setFont('Helvetica-Oblique', 9)
        c.drawString(margin, y - 12, 'Body image not found at frontend/static/human_body.png')

    # Affected parts list on the right side of image + connector arrows
    summary = report.get('risk_summary', {}) or {}
    organ_flags = summary.get('organ_flags', []) or []
    organ_labels = {
        'thyroid': 'Thyroid',
        'heart': 'Heart',
        'lungs': 'Lungs',
        'liver': 'Liver',
        'kidney': 'Kidneys',
        'metabolic': 'Metabolic System',
        'electrolytes': 'Electrolyte Balance',
        'immune': 'Immune / Inflammation',
        'blood': 'Blood / Hematology',
        'body': 'General Body',
    }
    # Relative organ points calibrated for frontend/static/human_body.png
    organ_points = {
        'thyroid': (0.50, 0.136),
        'heart': (0.50, 0.268),
        'lungs': (0.50, 0.235),
        'liver': (0.428, 0.338),
        'kidney': (0.50, 0.407),
        'metabolic': (0.50, 0.350),
        'electrolytes': (0.50, 0.445),
        'immune': (0.50, 0.240),
        'blood': (0.50, 0.280),
        'body': (0.50, 0.330),
    }
    # Split parts left/right for cleaner full-page layout.
    if organ_flags:
        shown = organ_flags[:10]
        left_flags = []
        right_flags = []
        toggle_center = False
        for flag in shown:
            rel = organ_points.get(flag.get('organ', ''), organ_points['body'])
            if rel[0] < 0.5:
                left_flags.append(flag)
            elif rel[0] > 0.5:
                right_flags.append(flag)
            else:
                if toggle_center:
                    right_flags.append(flag)
                else:
                    left_flags.append(flag)
                toggle_center = not toggle_center

        max_rows = max(len(left_flags), len(right_flags), 1)
        top_y = height - margin - 46
        bottom_y = margin + 40
        row_step = (top_y - bottom_y) / max_rows

        left_x = margin + 6
        c.setFont('Helvetica-Bold', 11)
        c.drawString(left_x, height - margin - 10, 'Affected Parts')
        # Keep compact width; increase height instead for readability.
        max_box_w = 190
        right_x = width - margin - max_box_w
        c.drawString(right_x, height - margin - 10, 'Affected Parts')

        connector_lines = []
        c.setFont('Helvetica', 10)

        def _severity_color(sev: str):
            sev_l = (sev or 'low').lower()
            if sev_l == 'high':
                return colors.HexColor('#ff4f4f')
            if sev_l == 'moderate':
                return colors.HexColor('#ffb347')
            return colors.HexColor('#6bd4ff')

        def _fit_one_line(text: str, font_name: str, font_size: int, max_w: float):
            text = (text or '').strip()
            if pdfmetrics.stringWidth(text, font_name, font_size) <= max_w:
                return text
            ell = '...'
            while text and pdfmetrics.stringWidth(text + ell, font_name, font_size) > max_w:
                text = text[:-1]
            return (text + ell) if text else ell

        def _wrap_two_lines(text: str, font_name: str, font_size: int, max_w: float):
            words = (text or '').split()
            if not words:
                return ['']
            lines = []
            cur = ''
            for w in words:
                test = (cur + ' ' + w).strip()
                if pdfmetrics.stringWidth(test, font_name, font_size) <= max_w:
                    cur = test
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            if len(lines) <= 2:
                return lines
            # Collapse to two lines with ellipsis on last line.
            first = lines[0]
            rest = ' '.join(lines[1:])
            ell = '...'
            while rest and pdfmetrics.stringWidth(rest + ell, font_name, font_size) > max_w:
                rest = rest[:-1]
            return [first, (rest + ell) if rest else ell]

        box_h_base = 18
        pad_x = 6
        label_box_w = 190

        for i, flag in enumerate(left_flags):
            y_row = top_y - (i + 1) * row_step
            label = organ_labels.get(flag.get('organ', ''), flag.get('organ', 'Body'))
            sev = (flag.get('severity') or 'low').upper()
            label_text = _fit_one_line(label, 'Helvetica-Bold', 8, label_box_w - (pad_x * 2))
            sev_text = _fit_one_line(sev, 'Helvetica', 7, label_box_w - (pad_x * 2))
            box_h = box_h_base + 10  # explicitly taller box so second line fits
            box_color = _severity_color(flag.get('severity'))
            # Colored severity box behind label
            c.setFillColor(box_color)
            c.roundRect(left_x - 2, y_row - 10, label_box_w, box_h, 3, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont('Helvetica-Bold', 8)
            c.drawString(left_x + pad_x, y_row + 1, label_text)
            c.setFont('Helvetica', 7)
            c.drawString(left_x + pad_x, y_row - 8, sev_text)
            rel = organ_points.get(flag.get('organ', ''), organ_points['body'])
            organ_x = img_x + (img_w * rel[0])
            organ_y = img_y + (img_h * (1.0 - rel[1]))
            connector_lines.append((left_x - 2 + label_box_w, y_row - (box_h / 2) + 2, organ_x, organ_y, box_color))

        for i, flag in enumerate(right_flags):
            y_row = top_y - (i + 1) * row_step
            label = organ_labels.get(flag.get('organ', ''), flag.get('organ', 'Body'))
            sev = (flag.get('severity') or 'low').upper()
            label_text = _fit_one_line(label, 'Helvetica-Bold', 8, label_box_w - (pad_x * 2))
            sev_text = _fit_one_line(sev, 'Helvetica', 7, label_box_w - (pad_x * 2))
            box_h = box_h_base + 10
            box_color = _severity_color(flag.get('severity'))
            c.setFillColor(box_color)
            c.roundRect(right_x - 2, y_row - 10, label_box_w, box_h, 3, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont('Helvetica-Bold', 8)
            c.drawString(right_x + pad_x, y_row + 1, label_text)
            c.setFont('Helvetica', 7)
            c.drawString(right_x + pad_x, y_row - 8, sev_text)
            rel = organ_points.get(flag.get('organ', ''), organ_points['body'])
            organ_x = img_x + (img_w * rel[0])
            organ_y = img_y + (img_h * (1.0 - rel[1]))
            connector_lines.append((right_x - 6, y_row - (box_h / 2) + 2, organ_x, organ_y, box_color))

        # Draw connectors with small arrowheads
        import math
        for (sx, sy, ex, ey, col) in connector_lines:
            c.setStrokeColor(col)
            c.setLineWidth(1.35)
            c.line(sx, sy, ex, ey)
            ang = math.atan2(ey - sy, ex - sx)
            ah = 8.0
            aw = 3.8
            p1 = (ex, ey)
            p2 = (ex - ah * math.cos(ang) + aw * math.sin(ang), ey - ah * math.sin(ang) - aw * math.cos(ang))
            p3 = (ex - ah * math.cos(ang) - aw * math.sin(ang), ey - ah * math.sin(ang) + aw * math.cos(ang))
            c.setFillColor(col)
            path = c.beginPath()
            path.moveTo(*p1)
            path.lineTo(*p2)
            path.lineTo(*p3)
            path.close()
            c.drawPath(path, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.circle(ex, ey, 2.4, stroke=0, fill=1)
            c.setFillColor(colors.black)
    else:
        c.setFont('Helvetica', 10)
        c.drawString(margin + 8, height - margin - 36, '- No major organ-level issues detected')
    c.showPage()

    # Summary page (simple)
    y = height - margin
    summary = report.get('risk_summary', {})
    c.setFont('Helvetica-Bold', 18)
    c.drawString(margin, y, 'Summary')
    y -= line_height * 1.4

    c.setFont('Helvetica-Bold', 12)
    c.drawString(margin, y, 'Health Score')
    y -= line_height
    c.setFont('Helvetica', 11)
    c.drawString(margin, y, f"{summary.get('health_score', 'N/A')} / 100  -  {summary.get('score_label', 'N/A')}")
    y -= line_height * 1.2

    c.setFont('Helvetica-Bold', 12)
    c.drawString(margin, y, 'Counts')
    y -= line_height
    c.setFont('Helvetica', 11)
    c.drawString(margin, y, f"Normal: {summary.get('normal_count', 0)}   Borderline: {summary.get('borderline_count', 0)}   Abnormal: {summary.get('abnormal_count', 0)}")
    y -= line_height * 1.6

    c.setFont('Helvetica-Bold', 12)
    c.drawString(margin, y, 'Risk Alerts')
    y -= line_height
    c.setFont('Helvetica', 10)
    risks = summary.get('risks', [])
    if risks:
        max_risks = min(6, len(risks))
        for i in range(max_risks):
            risk = risks[i]
            if y < margin + 140:
                break

            c.setFillColor(_status_color(risk.get('severity', '')))
            c.rect(margin, y - 4, 6, 6, fill=1, stroke=0)
            c.setFillColor(colors.black)
            c.setFont('Helvetica-Bold', 10)
            header = f"{risk.get('name', '')} ({risk.get('severity', '')})"
            c.drawString(margin + 12, y, header)
            y -= text_leading

            advice = risk.get('advice', '') or ''
            y = _draw_wrapped_paragraph(
                c,
                advice,
                x=margin + 12,
                y=y,
                max_width=(width - 2 * margin - 12),
                font_name='Helvetica-Oblique',
                font_size=9,
                leading=12,
            )
            y -= 8
    else:
        c.drawString(margin, y, 'No significant risks detected.')
        y -= line_height

    # Go to next page for abnormal results only (keeps PDF simple)
    c.showPage()

    # Abnormal results page
    y = height - margin
    c.setFont('Helvetica-Bold', 18)
    c.drawString(margin, y, 'Abnormal Results')
    y -= line_height * 1.2

    params = report.get('parameters', [])
    abnormal_params = [p for p in params if p.get('status') and p.get('status') != 'Normal']
    if abnormal_params:
        def _severity_rank(st: str) -> int:
            # Borderline is less severe than explicit High/Low.
            if not st:
                return 0
            if 'Borderline' in st:
                return 1
            if 'High' in st or st == 'Low':
                return 2
            if 'Low' in st:
                return 2
            return 0

        abnormal_params = sorted(abnormal_params, key=lambda p: _severity_rank(p.get('status', '')), reverse=True)
        total_abnormal = len(abnormal_params)
        display_abnormal_count = min(8, total_abnormal)
        abnormal_params_display = abnormal_params[:display_abnormal_count]

        for param in abnormal_params_display:
            name = param.get('name', '')
            status = param.get('status', '')
            value = param.get('value', '')
            unit = param.get('unit', '')
            normal_min = param.get('normal_min', '')
            normal_max = param.get('normal_max', '')
            explanation = param.get('explanation', '') or ''

            # Header line
            c.setFillColor(colors.black)
            c.setFont('Helvetica-Bold', 12)
            if y < margin + 60:
                c.showPage()
                y = height - margin
            c.drawString(margin + 10, y, f"{name}")
            y -= text_leading

            c.setFont('Helvetica', 10)
            status_color = _status_color(status)
            c.setFillColor(status_color)
            c.rect(margin + 10, y - 4, 6, 6, fill=1, stroke=0)
            c.setFillColor(colors.black)
            c.drawString(margin + 24, y, f"{status}")
            c.drawRightString(width - margin - 10, y, f"{value} {unit}".strip())
            y -= text_leading

            c.setFont('Helvetica', 9)
            norm = f"Normal Range: {normal_min}-{normal_max} {unit}".strip()
            c.drawString(margin + 10, y, norm)
            y -= text_leading

            # Explanation (wrapped + paginated)
            y = _draw_wrapped_paragraph_with_page_breaks(
                c,
                explanation,
                x=margin + 10,
                y=y,
                max_width=(width - 2 * margin - 20),
                font_name='Helvetica-Oblique',
                font_size=9,
                leading=12,
                color=colors.black,
                page_height=height,
                page_margin=margin,
            )

            # spacing before next parameter
            y -= 12

        if total_abnormal > display_abnormal_count:
            if y < margin + 40:
                c.showPage()
                y = height - margin
            c.setFont('Helvetica-Oblique', 10)
            c.setFillColor(colors.black)
            c.drawString(
                margin + 10,
                y,
                f"Showing top {display_abnormal_count} abnormal results. See the full list in the dashboard.",
            )
    else:
        c.setFont('Helvetica', 11)
        c.drawString(margin, y, 'No abnormal parameters available.')

    # Clinician-ready summary mention (patient-friendly PDF still stays simple)
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Clinician Summary')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)

    # Keep this short and structured to avoid “jumbled” output.
    mention_points = [
        'Problem list (key abnormal patterns and grouped risks)',
        'Likely differentials (educational; not a diagnosis)',
        'What to ask next (questions and suggested follow-ups)',
    ]
    for pt in mention_points:
        y = _draw_wrapped_paragraph(
            c,
            '• ' + pt,
            x=margin,
            y=y,
            max_width=(width - 2 * margin),
            font_name='Helvetica',
            font_size=10,
            leading=12,
        )
        y -= 4

    y -= 6
    y = _draw_wrapped_paragraph(
        c,
        'Download the “Clinician PDF” button on the dashboard to get the full clinician-ready report.',
        x=margin,
        y=y,
        max_width=(width - 2 * margin),
        font_name='Helvetica-Oblique',
        font_size=9,
        leading=12,
    )

    # Patient disclaimer / note
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 14)
    c.drawString(margin, y, 'Important Note')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)
    y = _draw_wrapped_paragraph_with_page_breaks(
        c,
        'This report is for educational purposes and is not a medical diagnosis. '
        'Consult your doctor for medical advice.',
        x=margin,
        y=y,
        max_width=(width - 2 * margin),
        font_name='Helvetica',
        font_size=10,
        leading=14,
        color=colors.black,
        page_height=height,
        page_margin=margin,
    )
    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def generate_clinician_report_pdf(report: dict) -> bytes:
    """
    Generate a doctor-ready clinician summary PDF.
    This is intended to be structured and less “patient chatty” than the patient version.
    """
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margin = 0.6 * inch
    line_height = 14
    text_leading = 14

    # Simple educational differential mapping by risk name.
    # (These are NOT medical diagnoses; they are common considerations based on the flagged pattern.)
    risk_differentials = {
        "Diabetes Risk": [
            "Prediabetes or type 2 diabetes (consider HbA1c confirmation if needed)",
            "Medication/supplement-related hyperglycemia (e.g., steroids)",
            "Acute illness/stress hyperglycemia",
        ],
        "Anemia Risk": [
            "Iron deficiency anemia vs anemia of chronic inflammation",
            "Occult blood loss or nutritional deficiency (B12/folate, iron)",
            "Hemolysis or other hematologic causes (if indices suggest)",
        ],
        "Heart Disease Risk": [
            "Atherogenic dyslipidemia (confirm repeat fasting profile if appropriate)",
            "Secondary causes of dyslipidemia (thyroid status, diabetes control)",
            "Cardiometabolic syndrome risk",
        ],
        "Liver Concern": [
            "Fatty liver disease (metabolic-associated)",
            "Viral/autoimmune hepatitis work-up depending on history",
            "Medication/alcohol-related liver injury",
        ],
        "Kidney Concern": [
            "Dehydration/volume depletion vs intrinsic renal causes",
            "Medication-related or NSAID-related kidney stress",
            "Consider urine studies and trend creatinine/urea",
        ],
        "Thyroid Disorder": [
            "Primary thyroid dysfunction (hypo- or hyperthyroidism)",
            "Medication effects (e.g., biotin can interfere with some assays)",
            "Consider repeat TSH + free T4 (and free T3 if indicated)",
        ],
        "Vitamin Deficiency": [
            "Dietary deficiency or malabsorption",
            "Corrective supplementation and follow-up labs",
            "Review medications affecting absorption (e.g., PPIs)",
        ],
        "Infection / Inflammation": [
            "Acute infection vs chronic inflammatory state",
            "Correlate with symptoms and clinical exam",
            "Consider CRP/ESR trends and additional work-up if persistent",
        ],
        "Electrolyte Imbalance": [
            "Hydration/renal handling issues",
            "Dietary intake and medication review (diuretics, ACE inhibitors, etc.)",
            "Consider repeat electrolytes and ECG correlation when relevant",
        ],
    }

    def _normalize_whitespace(s: str) -> str:
        return " ".join((s or "").split())

    def _truncate(s: str, max_chars: int = 180) -> str:
        s = _normalize_whitespace(s)
        if len(s) <= max_chars:
            return s
        return s[: max_chars - 3].rstrip() + "..."

    # Cover page
    c.setFont('Helvetica-Bold', 22)
    c.drawCentredString(width / 2, height - 1.2 * inch, 'MedInsight AI')
    c.setFont('Helvetica', 14)
    c.drawCentredString(width / 2, height - 1.7 * inch, 'Clinician Summary (Doctor-Ready)')
    c.setFont('Helvetica', 11)
    c.drawString(margin, height - 2.4 * inch, f"Report ID: {report.get('id', 'N/A')}")
    c.drawString(margin, height - 2.6 * inch, f"Filename: {report.get('filename', 'N/A')}")
    c.drawString(margin, height - 2.8 * inch, f"Generated on: {report.get('timestamp', 'N/A')}")
    c.setFont('Helvetica-Oblique', 9)
    c.drawString(margin, height - 3.2 * inch, "Educational summary for clinical context; not a diagnosis.")
    c.showPage()

    summary = report.get('risk_summary', {}) or {}
    risks = summary.get('risks', []) or []
    parameters = report.get('parameters', []) or []

    # Problem list
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Problem List')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)

    top_risks = risks[:8]
    if not top_risks:
        c.drawString(margin, y, "No grouped risks detected.")
        y -= line_height
    else:
        for risk in top_risks:
            if y < margin + 120:
                c.showPage()
                y = height - margin
            name = risk.get('name', '')
            severity = risk.get('severity', '')
            matched = risk.get('matched_params', []) or []
            matched_preview = ", ".join(matched[:8]) if matched else "—"
            c.setFont('Helvetica-Bold', 12)
            c.drawString(margin, y, f"{name} ({severity})")
            y -= text_leading
            c.setFont('Helvetica', 10)
            y = _draw_wrapped_paragraph(
                c,
                f"Matched parameters: {matched_preview}",
                x=margin,
                y=y,
                max_width=(width - 2 * margin),
                font_name='Helvetica',
                font_size=10,
                leading=12,
            )
            y -= 4
            advice = risk.get('advice', '') or ''
            c.setFont('Helvetica-Oblique', 9)
            y = _draw_wrapped_paragraph(
                c,
                f"Clinical note: {_truncate(advice, 220)}",
                x=margin,
                y=y,
                max_width=(width - 2 * margin),
                font_name='Helvetica-Oblique',
                font_size=9,
                leading=12,
            )
            y -= 10

    # Key abnormalities
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Key Abnormalities')
    y -= line_height * 1.2

    abnormal_params = [p for p in parameters if p.get('status') and p.get('status') != 'Normal']
    if abnormal_params:
        # Sort: High/Low severity first, then borderline.
        def _severity_rank(st: str) -> int:
            if not st:
                return 0
            if 'Borderline' in st:
                return 1
            if 'High' in st or st == 'Low':
                return 2
            if 'Low' in st:
                return 2
            return 0

        abnormal_params = sorted(abnormal_params, key=lambda p: _severity_rank(p.get('status', '')), reverse=True)
        abnormal_params = abnormal_params[:12]

        for p in abnormal_params:
            if y < margin + 120:
                c.showPage()
                y = height - margin
            name = p.get('name', '')
            status = p.get('status', '')
            value = p.get('value', '')
            unit = p.get('unit', '')
            normal_min = p.get('normal_min', '')
            normal_max = p.get('normal_max', '')
            expl = p.get('explanation', '') or ''

            c.setFont('Helvetica-Bold', 11)
            c.drawString(margin, y, name)
            y -= 12
            c.setFont('Helvetica', 10)
            c.drawString(margin, y, f"Status: {status}")
            y -= 12
            c.drawString(margin, y, f"Value: {str(value)} {str(unit)}".strip())
            y -= 12
            c.drawString(margin, y, f"Normal range: {normal_min}-{normal_max} {str(unit)}".strip())
            y -= 12
            c.setFont('Helvetica-Oblique', 9)
            y = _draw_wrapped_paragraph(
                c,
                f"Interpretation: {_truncate(expl, 200)}",
                x=margin,
                y=y,
                max_width=(width - 2 * margin),
                font_name='Helvetica-Oblique',
                font_size=9,
                leading=12,
            )
            y -= 10
    else:
        c.setFont('Helvetica', 10)
        c.drawString(margin, y, "No abnormal parameters detected.")

    # Likely differentials
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Likely Differentials')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)

    if top_risks:
        for risk in top_risks[:5]:
            if y < margin + 160:
                c.showPage()
                y = height - margin
            name = risk.get('name', '')
            diffs = risk_differentials.get(name, [
                "Consider common secondary causes and review clinical context",
                "Correlate with symptoms and medication history",
                "Confirm with repeat labs or targeted tests when clinically appropriate",
            ])
            c.setFont('Helvetica-Bold', 12)
            c.drawString(margin, y, name)
            y -= 12
            c.setFont('Helvetica', 10)
            for d in diffs:
                y = _draw_wrapped_paragraph(
                    c,
                    '• ' + d,
                    x=margin,
                    y=y,
                    max_width=(width - 2 * margin),
                    font_name='Helvetica',
                    font_size=10,
                    leading=12,
                )
                y -= 2
            y -= 10
    else:
        c.drawString(margin, y, "No risks detected; differentials omitted.")

    # Suggested questions / next steps
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'What to Ask Next')
    y -= line_height * 1.2
    questions = [
        "Any current symptoms (e.g., fatigue, weight change, polyuria/polydipsia, bleeding/bruising, fever)?",
        "Medication history and supplements (including recent steroid use, diuretics, PPIs, biotin, NSAIDs).",
        "Dietary pattern and hydration status (and fasting state timing if diabetes-related labs).",
        "Duration of abnormalities (how long have these values been trending, if prior reports exist?).",
        "Any relevant medical history (family history, chronic illnesses, recent infections).",
        "If abnormalities persist: which follow-up tests would be clinically appropriate (repeat labs, targeted markers)?",
        "When to seek urgent evaluation (e.g., very high/very low critical values or concerning symptoms).",
    ]
    c.setFont('Helvetica', 10)
    for q in questions:
        if y < margin + 80:
            c.showPage()
            y = height - margin
        y = _draw_wrapped_paragraph(
            c,
            '• ' + q,
            x=margin,
            y=y,
            max_width=(width - 2 * margin),
            font_name='Helvetica',
            font_size=10,
            leading=12,
        )
        y -= 2

    # Disclaimer
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 14)
    c.drawString(margin, y, 'Disclaimer')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)
    y = _draw_wrapped_paragraph_with_page_breaks(
        c,
        'This PDF is generated from extracted lab values and is intended for educational context only. '
        'It should not be used as a medical diagnosis. A licensed clinician should interpret results in the full clinical context.',
        x=margin,
        y=y,
        max_width=(width - 2 * margin),
        font_name='Helvetica',
        font_size=10,
        leading=14,
        color=colors.black,
        page_height=height,
        page_margin=margin,
    )

    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def generate_pro_report_pdf(report: dict) -> bytes:
    """
    Generate a detailed "Pro" PDF report.
    Includes complete extracted text, full parameter list, and full risk detail.
    """
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    margin = 0.6 * inch
    line_height = 14

    report_id = report.get('id', 'N/A')
    filename = report.get('filename', 'N/A')
    ts = report.get('timestamp', 'N/A')
    parameters = report.get('parameters', []) or []
    risks = ((report.get('risk_summary') or {}).get('risks') or [])
    raw_text = report.get('raw_text', '') or ''

    # Cover
    c.setFont('Helvetica-Bold', 24)
    c.drawCentredString(width / 2, height - 1.2 * inch, 'MedInsight AI')
    c.setFont('Helvetica', 14)
    c.drawCentredString(width / 2, height - 1.7 * inch, 'Pro Detailed Medical Report')
    c.setFont('Helvetica', 11)
    c.drawString(margin, height - 2.4 * inch, f"Report ID: {report_id}")
    c.drawString(margin, height - 2.6 * inch, f"Filename: {filename}")
    c.drawString(margin, height - 2.8 * inch, f"Generated on: {ts}")
    c.setFont('Helvetica-Oblique', 9)
    c.drawString(margin, height - 3.2 * inch, 'Detailed export for paid users: complete extracted context + full analysis.')
    c.showPage()

    # Contents
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Contents')
    y -= line_height * 1.6
    c.setFont('Helvetica', 11)
    c.drawString(margin, y, '1. Executive Summary')
    y -= line_height
    c.drawString(margin, y, '2. Full Parameter Details')
    y -= line_height
    c.drawString(margin, y, '3. Full Risk Analysis')
    y -= line_height
    c.drawString(margin, y, '4. Original Extracted Report Text')
    c.showPage()

    # Executive summary
    summary = report.get('risk_summary', {}) or {}
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Executive Summary')
    y -= line_height * 1.2

    total_params = summary.get('total_parameters', len(parameters))
    abnormal = summary.get('abnormal_count', 0)
    borderline = summary.get('borderline_count', 0)
    normal = summary.get('normal_count', 0)
    score = summary.get('health_score', 'N/A')
    score_label = summary.get('score_label', '')

    c.setFont('Helvetica', 11)
    c.drawString(margin, y, f"Total parameters: {total_params}")
    y -= line_height
    c.drawString(margin, y, f"Normal: {normal}   Borderline: {borderline}   Abnormal: {abnormal}")
    y -= line_height
    c.drawString(margin, y, f"Health score: {score} ({score_label})")
    y -= line_height * 1.4

    c.setFont('Helvetica-Bold', 12)
    c.drawString(margin, y, 'Top risk flags:')
    y -= line_height
    c.setFont('Helvetica', 10)
    if not risks:
        c.drawString(margin, y, 'No grouped risk flags found.')
        y -= line_height
    else:
        for r in risks[:8]:
            if y < margin + 80:
                c.showPage()
                y = height - margin
                c.setFont('Helvetica', 10)
            txt = f"- {r.get('name', 'Risk')} ({(r.get('severity', '') or '').upper()}), matched: {', '.join((r.get('matched_params') or [])[:8]) or '—'}"
            y = _draw_wrapped_paragraph(
                c, txt, margin, y, width - 2 * margin, 'Helvetica', 10, 12
            ) - 2

    # Full parameter details
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Full Parameter Details')
    y -= line_height * 1.2

    if not parameters:
        c.setFont('Helvetica', 10)
        c.drawString(margin, y, 'No parameters available.')
        y -= line_height
    else:
        for p in parameters:
            if y < margin + 120:
                c.showPage()
                y = height - margin
            name = p.get('name', '')
            status = p.get('status', '')
            value = p.get('value', '')
            unit = p.get('unit', '')
            nmin = p.get('normal_min', '')
            nmax = p.get('normal_max', '')
            expl = p.get('explanation', '') or ''

            c.setFont('Helvetica-Bold', 11)
            c.setFillColor(_status_color(status))
            c.drawString(margin, y, f"{name} ({status})")
            c.setFillColor(colors.black)
            y -= 12

            c.setFont('Helvetica', 10)
            c.drawString(margin, y, f"Value: {value} {unit}".strip())
            y -= 12
            c.drawString(margin, y, f"Normal range: {nmin} - {nmax} {unit}".strip())
            y -= 12
            y = _draw_wrapped_paragraph(
                c,
                f"Explanation: {expl or '—'}",
                margin,
                y,
                width - 2 * margin,
                'Helvetica-Oblique',
                9,
                12
            )
            y -= 8

    # Full risk analysis
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Full Risk Analysis')
    y -= line_height * 1.2
    c.setFont('Helvetica', 10)

    if not risks:
        c.drawString(margin, y, 'No risk groups generated.')
        y -= line_height
    else:
        for r in risks:
            if y < margin + 120:
                c.showPage()
                y = height - margin
            name = r.get('name', 'Risk')
            severity = (r.get('severity', '') or '').upper()
            matched = ', '.join(r.get('matched_params', []) or []) or '—'
            advice = r.get('advice', '') or '—'
            c.setFont('Helvetica-Bold', 11)
            c.drawString(margin, y, f"{name} ({severity})")
            y -= 12
            c.setFont('Helvetica', 10)
            y = _draw_wrapped_paragraph(c, f"Matched parameters: {matched}", margin, y, width - 2 * margin, 'Helvetica', 10, 12)
            y = _draw_wrapped_paragraph(c, f"Guidance: {advice}", margin, y, width - 2 * margin, 'Helvetica-Oblique', 9, 12)
            y -= 8

    # Original extracted text
    c.showPage()
    y = height - margin
    c.setFont('Helvetica-Bold', 16)
    c.drawString(margin, y, 'Original Extracted Report Text')
    y -= line_height * 1.2
    y = _draw_wrapped_paragraph_with_page_breaks(
        c,
        raw_text if raw_text.strip() else '(No extracted text available)',
        x=margin,
        y=y,
        max_width=(width - 2 * margin),
        font_name='Helvetica',
        font_size=9,
        leading=12,
        color=colors.black,
        page_height=height,
        page_margin=margin,
    )

    c.save()
    buffer.seek(0)
    return buffer.getvalue()

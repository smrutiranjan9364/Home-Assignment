import io

import qrcode
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


def label_pdf(asset):
    """One 90x50 mm label: QR code of the tag id plus name, tag and category."""
    img = qrcode.make(asset.tag_id).convert("RGB")
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(90 * mm, 50 * mm))
    pdf.drawImage(ImageReader(img), 4 * mm, 5 * mm, 40 * mm, 40 * mm)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(48 * mm, 36 * mm, asset.name[:22])
    pdf.setFont("Helvetica", 9)
    pdf.drawString(48 * mm, 29 * mm, f"Tag: {asset.tag_id}"[:26])
    pdf.drawString(48 * mm, 23 * mm, asset.category[:26])
    pdf.setFont("Helvetica", 7)
    pdf.drawString(48 * mm, 8 * mm, "TrackPoint")
    pdf.save()
    return buffer.getvalue()

"""QR code image generation service."""

import io
import qrcode
from qrcode.constants import ERROR_CORRECT_M


def generate_qr_png(url: str, box_size: int = 10, border: int = 3) -> bytes:
    """Generate a high-contrast PNG QR code for the public joining URL."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#060812", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()

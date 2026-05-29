"""
OCR & Document Processing Module.
Extracts text from PDF files and images.
"""

import io
import os

def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from a PDF file using pdfplumber."""
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

                # Also try extracting tables
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if row:
                            cleaned = [str(cell).strip() if cell else "" for cell in row]
                            text_parts.append(" | ".join(cleaned))

        return "\n".join(text_parts)
    except Exception as e:
        print(f"PDF extraction error: {e}")
        return ""


def extract_text_from_image(file_bytes: bytes) -> str:
    """Extract text from an image using pytesseract OCR."""
    try:
        from PIL import Image
        import pytesseract

        image = Image.open(io.BytesIO(file_bytes))
        text = pytesseract.image_to_string(image)
        return text
    except ImportError:
        print("pytesseract not available, returning empty string")
        return ""
    except Exception as e:
        print(f"Image OCR error: {e}")
        return ""


def extract_text(file_bytes: bytes, filename: str) -> str:
    """
    Extract text from a file based on its extension.
    Supports PDF, images (jpg, jpeg, png), and plain text files.
    """
    ext = os.path.splitext(filename.lower())[1]

    if ext == ".pdf":
        text = extract_text_from_pdf(file_bytes)
        if not text.strip():
            # Fallback: try OCR on PDF pages
            text = extract_text_from_image(file_bytes)
        return text

    elif ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif"]:
        return extract_text_from_image(file_bytes)

    elif ext in [".txt", ".csv"]:
        return file_bytes.decode("utf-8", errors="ignore")

    else:
        # Try as text
        try:
            return file_bytes.decode("utf-8", errors="ignore")
        except Exception:
            return ""

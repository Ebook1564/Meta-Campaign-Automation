import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.environ["PYTHONIOENCODING"] = "utf-8"

import sys
sys.stdout.reconfigure(encoding='utf-8')

import easyocr
from PIL import Image
from pathlib import Path
import re


class OCREngine:
    def __init__(self):
        self.reader = easyocr.Reader(['en'], gpu=False, verbose=False)

    def extract_text(self, image_path: str) -> str:
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"Image not found: {image_path}")

        results = self.reader.readtext(str(path))

        texts = []
        for (bbox, text, confidence) in results:
            if confidence > 0.3:
                text = self._fix_ocr_errors(text)
                texts.append(text)

        return "\n".join(texts)

    def _fix_ocr_errors(self, text: str) -> str:
        text = re.sub(r'(?<=\d)S(?=CR)', '5', text)
        text = re.sub(r'(?<=\d)s(?=cr)', '5', text)
        text = re.sub(r'(?<=\d)O(?=CR)', '0', text)
        text = re.sub(r'(?<=\d)o(?=cr)', '0', text)
        text = re.sub(r'(?<=\+)9(?=\d{9,10})', '9', text)
        text = re.sub(r'\bSCR\b', '5CR', text)
        text = re.sub(r'\bscr\b', '5cr', text)
        text = re.sub(r'SCR', '5CR', text)
        text = re.sub(r'scr', '5cr', text)

        text = re.sub(r'ICR\b', '₹', text)
        text = re.sub(r'\bICR\s*', '₹', text)
        text = re.sub(r'(?<!\w)(\d+CR)\s+(\d+CR)(?!\w)', r'₹\1 - ₹\2', text)
        text = re.sub(r'(?<!\w)(\d+CR)(?!\w)', r'₹\1', text)
        text = re.sub(r'₹\s*₹', '₹', text)
        text = re.sub(r'₹\s+', '₹', text)

        return text

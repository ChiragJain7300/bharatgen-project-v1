"""Google Colab helper: run bharatgenai/Patram1.5-7B on synthetic triplets and populate data/cache/raw/.

Usage in Google Colab (L4 / A100 GPU runtime recommended for BF16):
    1. Clone your repo or upload config/, src/, gen/, and data/synthetic/.
    2. Install deps:
         !pip install -q -e . transformers accelerate torch pymupdf
    3. Run this script:
         !python colab_run_patram.py
    4. Download `patram_cache.zip` and unzip into your local `data/cache/raw/` folder.
"""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

import fitz  # PyMuPDF
import torch
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

from auditor.extract import extract_dual_pass
from auditor.patram import DiskCacheClient
from auditor.schema import DocType

MODEL_ID = "bharatgenai/Patram1.5-7B"


def pdf_first_page_to_pil(pdf_path: Path, dpi: int = 180) -> Image.Image:
    """Render the first page of a PDF to an RGB PIL Image using PyMuPDF."""
    doc = fitz.open(str(pdf_path))
    page = doc.load_page(0)
    pix = page.get_pixmap(dpi=dpi)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    doc.close()
    return img


class PatramColabBackend:
    """Hugging Face Transformers backend implementing PatramBackend protocol."""

    def __init__(self, model_id: str = MODEL_ID, *, max_new_tokens: int = 1024) -> None:
        self.max_new_tokens = max_new_tokens
        dtype = torch.bfloat16 if torch.cuda.is_available() and torch.cuda.is_bf16_supported() else torch.float16
        print(f"Loading {model_id} ({dtype})...")
        self.processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
        self.model = AutoModelForImageTextToText.from_pretrained(
            model_id,
            torch_dtype=dtype,
            device_map="auto",
            trust_remote_code=True,
        )
        self.model.eval()

    def generate(self, image_bytes: bytes, prompt_version: str, prompt_text: str) -> str:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": img},
                    {"type": "text", "text": prompt_text},
                ],
            }
        ]
        inputs = self.processor.apply_chat_template(
            messages,
            add_generation_prompt=True,
            tokenize=True,
            return_dict=True,
            return_tensors="pt",
        ).to(self.model.device)

        with torch.inference_mode():
            output_ids = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False)

        prompt_len = inputs["input_ids"].shape[-1]
        generated = output_ids[0, prompt_len:]
        return self.processor.decode(generated, skip_special_tokens=True).strip()


def populate_cache(data_dir: Path = Path("data/synthetic"), cache_dir: Path = Path("data/cache/raw")) -> None:
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Run `python -m gen.generate` first to create {manifest_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    backend = PatramColabBackend()
    client = DiskCacheClient(cache_dir=cache_dir, backend=backend, live=True)

    doc_type_map: dict[str, DocType] = {"po": "PO", "challan": "CHALLAN", "invoice": "INVOICE"}
    total_cases = len(manifest["cases"])

    for idx, case in enumerate(manifest["cases"], start=1):
        print(f"[{idx}/{total_cases}] Processing {case['case_id']}...")
        for key, doc_type in doc_type_map.items():
            rel = case["files"].get(key)
            if not rel:
                continue
            pdf_path = data_dir / rel
            img = pdf_first_page_to_pil(pdf_path)
            extract_dual_pass(img, doc_type, client)

    zip_path = shutil.make_archive("patram_cache", "zip", root_dir=str(cache_dir))
    print(f"Done! Download {zip_path} and unzip into data/cache/raw/ on your local machine.")


if __name__ == "__main__":
    populate_cache()

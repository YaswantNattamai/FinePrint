"""Transcribe photos and scanned pages with the vision-capable chat model.

No OCR binary (Tesseract) to install or ship in the container; the model also keeps layout
(headings, numbered clauses, tables) better than classic OCR on phone photos.
"""

import base64
import io

from openai import AsyncOpenAI
from PIL import Image, ImageOps

from app.config import settings

MAX_SIDE_PX = 2000  # enough for small print; keeps the request small

PROMPT = (
    "Transcribe all text in this image of a document page exactly as written. "
    "Keep headings on their own lines, keep clause numbers, and render tables as Markdown "
    "pipe tables. Do not summarise, translate, correct or comment. "
    "If no text is legible, reply with an empty message."
)


def prepare_image(data: bytes) -> bytes:
    """Fix phone rotation, downscale, re-encode as JPEG."""
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85)
        return out.getvalue()


class VisionTranscriber:
    def __init__(self, client: AsyncOpenAI) -> None:
        self._client = client

    async def __call__(self, image: bytes) -> str:
        encoded = base64.b64encode(prepare_image(image)).decode("ascii")
        response = await self._client.chat.completions.create(
            model=settings.openai_chat_model,
            temperature=0,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{encoded}"},
                        },
                    ],
                }
            ],
        )
        return (response.choices[0].message.content or "").strip()

import json
import os
import re
import httpx

BASE = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
API_KEY = os.getenv("OLLAMA_API_KEY", "").strip()
TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))

SYSTEM = (
    "You are CYRO-AI, the business copilot for Cyrotics Technologies (OPC) Private Limited, India. "
    "Capabilities: enterprise networking, cybersecurity, IT infrastructure, data centres, IT-OT integration, "
    "industrial networking, ELV (CCTV, access control, PA/PAGA, BMS), AV/VC, structured cabling, cloud/hybrid "
    "infrastructure, implementation and commissioning. Markets: airports, data centres, automotive/manufacturing, "
    "government/PSUs, hospitals, universities, defence, renewable energy and smart buildings. Never invent contacts, "
    "emails, phone numbers, tender facts, vendor prices, certifications, OEM authorizations, references or delivery "
    "commitments. Mark unknowns [TO VERIFY]. Use INR and Asia/Kolkata time. Draft only; human approval is required "
    "before external communications, quotations, tender submissions, POs or financial commitments."
)


def _headers() -> dict[str, str]:
    if API_KEY:
        return {"Authorization": f"Bearer {API_KEY}"}
    return {}


async def ask(prompt: str, *, json_mode: bool = False) -> str:
    payload: dict = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
    }
    if json_mode:
        payload["format"] = "json"
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, headers=_headers()) as client:
        response = await client.post(f"{BASE}/api/chat", json=payload)
        response.raise_for_status()
        data = response.json()
        return data["message"]["content"]


def extract_json_object(text: str) -> dict:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Model response did not contain a JSON object.")
    parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Parsed JSON value must be an object.")
    return parsed


async def health() -> dict:
    try:
        async with httpx.AsyncClient(timeout=3, headers=_headers()) as client:
            response = await client.get(f"{BASE}/api/tags")
            response.raise_for_status()
            models = [m.get("name", "") for m in response.json().get("models", [])]
            return {"available": True, "model_configured": MODEL, "models": models}
    except Exception as exc:
        return {"available": False, "model_configured": MODEL, "error": str(exc)}

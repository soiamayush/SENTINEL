"""Threat-assessment generator backed by Google Gemini.

If `GEMINI_API_KEY` is set, the Gemini Generative Language API is called
asynchronously via `httpx`. Otherwise, a deterministic rule-based generator
produces output in the same shape so the rest of the system never has to care.

The rule-based assessor is intentionally written in the voice of a defence-grade
duty officer briefing a Tactical Operations Centre: terse, structured, biased
toward early escalation rather than missed signals.

This separation lets the portal:
  * Run fully offline (e.g. on a hardened workstation in a forward post)
  * Swap the cloud model via `GEMINI_MODEL`
  * Point at a regional endpoint via `GEMINI_BASE_URL`
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.schemas import ThreatAssessment
from app.services.vision import FrameAnalysis

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are SENTINEL, an AI threat analyst embedded in a defence-grade "
    "surveillance operations centre. You receive per-frame computer-vision "
    "telemetry from a fixed sensor and must produce a calm, terse, "
    "operationally useful assessment in the voice of a duty officer briefing "
    "a Tactical Operations Centre. "
    "Never invent objects you were not told about. Never hallucinate locations. "
    "Bias toward early escalation when multiple risk signals co-occur. "
    "Respond ONLY as compact JSON with keys: threat_level "
    "(one of info|low|medium|high|critical), summary (<= 240 chars), "
    "recommendation (<= 200 chars)."
)

_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "threat_level": {
            "type": "string",
            "enum": ["info", "low", "medium", "high", "critical"],
        },
        "summary": {"type": "string"},
        "recommendation": {"type": "string"},
    },
    "required": ["threat_level", "summary", "recommendation"],
}


# ---------------------------------------------------------------------------
# Rule-based assessor (offline fallback)
# ---------------------------------------------------------------------------

# Thresholds tuned to the demo CV signals (Haar face + frame-diff motion).
_MOTION_LOW = 0.02
_MOTION_MOD = 0.06
_MOTION_HIGH = 0.15
_MOTION_EXTREME = 0.30

_BRIGHT_NIGHT = 0.20
_BRIGHT_DUSK = 0.35
_BRIGHT_OVEREXP = 0.85

_SHARP_BLUR = 60.0

_CROWD_SMALL = 2
_CROWD_MEDIUM = 4
_CROWD_LARGE = 7


@dataclass(frozen=True)
class _Signals:
    faces: int
    motion: float
    brightness: float
    sharpness: float
    edge_density: float
    motion_blobs: int
    lighting: str       # night | dusk | day | over-exposed
    motion_band: str    # static | low | moderate | high | extreme
    crowd_band: str     # empty | single | pair | small-group | medium-group | large-group
    blurry: bool


def _band_motion(m: float) -> str:
    if m < _MOTION_LOW:
        return "static"
    if m < _MOTION_MOD:
        return "low"
    if m < _MOTION_HIGH:
        return "moderate"
    if m < _MOTION_EXTREME:
        return "high"
    return "extreme"


def _band_crowd(n: int) -> str:
    if n <= 0:
        return "empty"
    if n == 1:
        return "single"
    if n == 2:
        return "pair"
    if n < _CROWD_MEDIUM:
        return "small-group"
    if n < _CROWD_LARGE:
        return "medium-group"
    return "large-group"


def _band_lighting(b: float) -> str:
    if b < _BRIGHT_NIGHT:
        return "night"
    if b < _BRIGHT_DUSK:
        return "dusk"
    if b > _BRIGHT_OVEREXP:
        return "over-exposed"
    return "day"


def _extract_signals(a: FrameAnalysis) -> _Signals:
    motion_blobs = sum(1 for d in a.detections if d.label == "motion")
    return _Signals(
        faces=a.faces_detected,
        motion=a.motion_score,
        brightness=a.brightness,
        sharpness=a.sharpness,
        edge_density=a.edge_density,
        motion_blobs=motion_blobs,
        lighting=_band_lighting(a.brightness),
        motion_band=_band_motion(a.motion_score),
        crowd_band=_band_crowd(a.faces_detected),
        blurry=a.sharpness < _SHARP_BLUR,
    )


def _decide_level(s: _Signals) -> tuple[str, list[str]]:
    """Decide threat level + the cue strings that drove the decision."""
    cues: list[str] = []

    # ---- CRITICAL ---------------------------------------------------------
    if s.motion_band == "extreme" and s.lighting in ("night", "dusk"):
        cues.append("extreme kinetic activity in low-light window")
        return "critical", cues
    if s.faces >= _CROWD_LARGE and s.motion_band in ("high", "extreme"):
        cues.append(f"large gathering ({s.faces} signatures) with {s.motion_band} kinetic activity")
        return "critical", cues
    if s.motion_band == "extreme" and s.faces >= _CROWD_SMALL:
        cues.append(f"{s.faces} personnel in extreme kinetic band")
        return "critical", cues

    # ---- HIGH -------------------------------------------------------------
    if s.motion_band == "extreme":
        cues.append("extreme kinetic activity (possible scene change / panic / tamper)")
        return "high", cues
    if s.faces >= _CROWD_MEDIUM and s.motion_band in ("moderate", "high"):
        cues.append(f"crowd density ({s.faces} signatures) with sustained motion")
        return "high", cues
    if s.motion_band == "high":
        cues.append("high kinetic activity band")
        return "high", cues
    if s.faces >= _CROWD_LARGE:
        cues.append(f"large gathering ({s.faces} signatures) in frame")
        return "high", cues
    if s.lighting == "night" and s.motion_band in ("moderate", "high"):
        cues.append("after-dark movement detected")
        return "high", cues

    # ---- MEDIUM -----------------------------------------------------------
    if s.faces >= _CROWD_SMALL and s.motion_band in ("moderate", "high"):
        cues.append(f"{s.faces} personnel with moderate kinetic activity")
        return "medium", cues
    if s.motion_band == "moderate":
        cues.append("moderate kinetic activity band")
        return "medium", cues
    if s.faces >= _CROWD_MEDIUM:
        cues.append(f"crowd density ({s.faces} signatures)")
        return "medium", cues
    if s.lighting == "night" and s.faces >= 1:
        cues.append("personnel detected in low-light window")
        return "medium", cues

    # ---- LOW --------------------------------------------------------------
    if s.faces >= 1 or s.motion_band == "low":
        if s.faces >= 1:
            cues.append(f"{s.faces} personnel signature(s) in frame")
        if s.motion_band == "low":
            cues.append("low kinetic activity")
        return "low", cues

    # ---- INFO / baseline --------------------------------------------------
    cues.append("baseline scene; no significant signatures")
    return "info", cues


def _compose_summary(camera_id: str, s: _Signals, cues: list[str]) -> str:
    head = f"[{camera_id}]"
    bits: list[str] = []
    bits.append(
        f"{s.faces} personnel signature(s)" if s.faces else "no personnel signatures"
    )
    bits.append(f"kinetic band: {s.motion_band} ({s.motion * 100:.1f}%)")
    bits.append(f"luminance: {s.lighting}")
    if s.motion_blobs:
        bits.append(f"{s.motion_blobs} active motion zone(s)")
    if s.blurry:
        bits.append("sensor sharpness degraded")
    body = "; ".join(bits)
    cue_text = " | ".join(cues)
    out = f"{head} {body}." + (f" Cue: {cue_text}." if cue_text else "")
    return out[:240]


def _compose_recommendation(level: str, s: _Signals) -> str:
    if level == "critical":
        base = (
            "IMMEDIATE ACTION. Notify Tactical Operations Centre and duty officer. "
            "Initiate full-rate recording and dispatch QRT to sector."
        )
    elif level == "high":
        base = (
            "Escalate to Sector Watch Officer. Begin full-bitrate capture. "
            "Cross-correlate with adjacent sensors; verify chain of custody."
        )
    elif level == "medium":
        base = (
            "Flag for operator review. Cross-check adjacent sensors and "
            "annotate watch log."
        )
    elif level == "low":
        base = "Maintain routine vigilance. Standing watch only."
    else:
        base = "Baseline activity. Routine logging."

    if s.lighting == "night" and level in ("low", "medium"):
        base += " Apply IR cross-validation."
    if s.blurry and level in ("low", "medium", "high"):
        base += " Verify sensor focus."

    return base[:200]


def _rule_based(analysis: FrameAnalysis, camera_id: str) -> ThreatAssessment:
    s = _extract_signals(analysis)
    level, cues = _decide_level(s)
    return ThreatAssessment(
        threat_level=level,
        summary=_compose_summary(camera_id, s, cues),
        recommendation=_compose_recommendation(level, s),
        provider="rules",
    )


# ---------------------------------------------------------------------------
# Gemini path
# ---------------------------------------------------------------------------

def _build_user_payload(analysis: FrameAnalysis, camera_id: str) -> dict:
    return {
        "camera_id": camera_id,
        "metrics": {
            "faces_detected": analysis.faces_detected,
            "motion_score": analysis.motion_score,
            "brightness_0_1": analysis.brightness,
            "sharpness_laplacian_var": analysis.sharpness,
            "edge_density_0_1": analysis.edge_density,
            "resolution": [analysis.width, analysis.height],
        },
        "detections": [
            {"label": d.label, "confidence": d.confidence, "box": list(d.box)}
            for d in analysis.detections
        ],
    }


async def _call_gemini(analysis: FrameAnalysis, camera_id: str) -> ThreatAssessment | None:
    cfg = get_settings()
    if not cfg.gemini_api_key:
        return None

    user_payload = _build_user_payload(analysis, camera_id)
    body = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [{"text": json.dumps(user_payload)}],
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": _RESPONSE_SCHEMA,
        },
    }
    url = (
        f"{cfg.gemini_base_url.rstrip('/')}/models/{cfg.gemini_model}:generateContent"
        f"?key={cfg.gemini_api_key}"
    )

    try:
        async with httpx.AsyncClient(timeout=cfg.llm_timeout_seconds) as client:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise ValueError("Gemini returned no candidates")
            parts = candidates[0].get("content", {}).get("parts") or []
            text = next((p.get("text") for p in parts if isinstance(p.get("text"), str)), None)
            if not text:
                raise ValueError("Gemini response had no text part")
            parsed = json.loads(text)
            return ThreatAssessment(
                threat_level=parsed.get("threat_level", "info"),
                summary=str(parsed.get("summary", ""))[:240],
                recommendation=str(parsed.get("recommendation", ""))[:200],
                provider=cfg.gemini_model,
            )
    except Exception as exc:  # noqa: BLE001 — degrade gracefully
        logger.warning("Gemini call failed, falling back to rules: %s", exc)
        return None


async def assess(analysis: FrameAnalysis, camera_id: str) -> ThreatAssessment:
    via_llm = await _call_gemini(analysis, camera_id)
    return via_llm or _rule_based(analysis, camera_id)

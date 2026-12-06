"""
handler.py – Core logic for KinshipGraph & VIP Genealogist Pro
Standard library only, timezone-aware (Python 3.11+).
"""

from __future__ import annotations
import datetime
import decimal
import hashlib
import hmac
import json
import re
import urllib.parse
from typing import Any, Dict

try:
    import httpx
except ImportError:
    httpx = None

def _get_now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)

def _mod11(number: str) -> int:
    weights = list(range(len(number) + 1, 1, -1))
    total = sum(int(d) * w for d, w in zip(number, weights))
    remainder = total % 11
    return 0 if remainder < 2 else 11 - remainder

def _crc16_ccitt(data: bytes) -> int:
    crc = 0x0000
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = (crc << 1) ^ 0x1021 if (crc & 0x8000) else crc << 1
            crc &= 0xFFFF
    return crc

def _hmac_sign(message: str, secret: str) -> str:
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()

def _build_pix_brcode(payload: Dict[str, Any]) -> str:
    fields = [
        ("00", "01"),
        ("26", f"0012{payload['merchant_name'][:25]}"),
        ("52", "0000"),
        ("53", "986"),
        ("54", f"{payload['amount']:.2f}".replace(".", "")),
        ("58", "BR"),
        ("59", payload["merchant_name"][:25]),
        ("62", f"05{payload['txid'][:25]}"),
    ]
    raw = "".join(f"{id}{len(val):02}{val}" for id, val in fields)
    crc = f"{_crc16_ccitt(raw.encode()):04X}"
    return raw + f"6304{crc}"

def compute_kinship_probability(payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    uid, fid = payload.get("user_facebook_id", ""), payload.get("target_friend_id", "")
    if not (uid and fid): raise ValueError("Missing IDs")
    
    base_hash = hashlib.sha256(f"{uid}:{fid}".encode()).hexdigest()
    base_score = int(base_hash[:8], 16) / 0xFFFFFFFF
    depth_factor = {"shallow": 0.8, "deep": 1.0, "deep_facial_and_graph_vector": 1.2}.get(payload.get("analysis_depth"), 0.9)
    probability = min(100, round(base_score * depth_factor * 100, 2))
    
    return {
        "kinship_probability": probability,
        "timestamp": _get_now().isoformat(),
    }

def generate_vip_badge(payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    user_id = payload.get("user_facebook_id", "")
    tier = payload.get("cronocoins_tier", "silver")
    expiry = _get_now() + datetime.timedelta(days=90)
    
    return {
        "badge_token": _hmac_sign(f"{user_id}:{tier}", tenant_ctx.get("hmac_secret", "s")),
        "expires_at": expiry.isoformat(),
    }

def process_cronocoins_checkout(payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    amount = decimal.Decimal(str(payload.get("amount", "0")))
    total = (amount * decimal.Decimal("1.025")).quantize(decimal.Decimal("0.01"))
    
    return {
        "total_amount": str(total),
        "brcode": _build_pix_brcode({"merchant_name": "KinshipGraph", "amount": total, "txid": "TX123"}),
        "timestamp": _get_now().isoformat(),
    }

def execute_action(action: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    actions = {
        "compute_kinship_probability": compute_kinship_probability,
        "generate_vip_badge": generate_vip_badge,
        "process_cronocoins_checkout": process_cronocoins_checkout
    }
    if action not in actions: raise ValueError(f"Unknown: {action}")
    return actions[action](payload, tenant_ctx)

def handle_webhook(event_type: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    mapping = {"orders/paid": "generate_vip_badge", "friendship.new": "compute_kinship_probability"}
    action = mapping.get(event_type)
    if not action: return {"handled": False}
    return {"handled": True, "event_type": event_type, "result": execute_action(action, payload, tenant_ctx)}
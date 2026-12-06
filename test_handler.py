from __future__ import annotations
import datetime
import decimal
import pytest
from handler import execute_action, handle_webhook

@pytest.fixture
def base_tenant_context() -> dict:
    return {
        "tenant_id": "tenant_prod_7788",
        "hmac_secret": "super_secret_key_999",
        "region": "br-south",
    }

@pytest.fixture
def sample_payload() -> dict:
    return {
        "user_facebook_id": "fb_usr_998372104",
        "target_friend_id": "fb_usr_883492019",
        "analysis_depth": "deep_facial_and_graph_vector",
        "cronocoins_tier": "gold_badge_bundle",
        "asaas_pix_enabled": True,
        "whatsapp_notification": True,
    }

def test_compute_kinship_probability_default_payload(sample_payload, base_tenant_context):
    result = execute_action("compute_kinship_probability", sample_payload, base_tenant_context)
    
    assert isinstance(result, dict)
    assert "kinship_probability" in result
    assert "timestamp" in result
    
    prob = result["kinship_probability"]
    assert isinstance(prob, (int, float, decimal.Decimal))
    assert 0 <= prob <= 100
    
    dt = datetime.datetime.fromisoformat(result["timestamp"])
    assert dt.tzinfo is not None

def test_secondary_actions_b2b_edge_cases(base_tenant_context):
    badge_payload = {
        "user_facebook_id": "fb_vip_corp_111",
        "cronocoins_tier": "platinum",
    }
    badge_result = execute_action("generate_vip_badge", badge_payload, base_tenant_context)
    assert "badge_token" in badge_result
    assert "expires_at" in badge_result
    assert len(badge_result["badge_token"]) == 64
    
    exp_dt = datetime.datetime.fromisoformat(badge_result["expires_at"])
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    delta_days = (exp_dt - now_dt).days
    assert 88 <= delta_days <= 90

    checkout_payload = {
        "amount": "150.50",
    }
    checkout_result = execute_action("process_cronocoins_checkout", checkout_payload, base_tenant_context)
    assert "total_amount" in checkout_result
    assert "brcode" in checkout_result
    assert "timestamp" in checkout_result
    
    expected_total = decimal.Decimal("150.50") * decimal.Decimal("1.025")
    expected_total_str = str(expected_total.quantize(decimal.Decimal("0.01")))
    assert checkout_result["total_amount"] == expected_total_str
    assert checkout_result["brcode"].startswith("000201")

def test_handle_webhook_meta_events(sample_payload, base_tenant_context):
    webhook_result_orders = handle_webhook("orders/paid", sample_payload, base_tenant_context)
    assert isinstance(webhook_result_orders, dict)
    assert webhook_result_orders["handled"] is True
    assert webhook_result_orders["event_type"] == "orders/paid"
    assert "result" in webhook_result_orders
    assert "badge_token" in webhook_result_orders["result"]

    webhook_result_friendship = handle_webhook("friendship.new", sample_payload, base_tenant_context)
    assert isinstance(webhook_result_friendship, dict)
    assert webhook_result_friendship["handled"] is True
    assert webhook_result_friendship["event_type"] == "friendship.new"
    assert "result" in webhook_result_friendship
    assert "kinship_probability" in webhook_result_friendship["result"]

    unknown_webhook = handle_webhook("unknown.event.type", sample_payload, base_tenant_context)
    assert unknown_webhook == {"handled": False}

def test_boundary_zero_invalid_values(base_tenant_context):
    empty_payload = {}
    with pytest.raises(ValueError, match="Missing IDs"):
        execute_action("compute_kinship_probability", empty_payload, base_tenant_context)

    partial_payload_1 = {"user_facebook_id": "fb_usr_123"}
    with pytest.raises(ValueError, match="Missing IDs"):
        execute_action("compute_kinship_probability", partial_payload_1, base_tenant_context)

    partial_payload_2 = {"target_friend_id": "fb_usr_456"}
    with pytest.raises(ValueError, match="Missing IDs"):
        execute_action("compute_kinship_probability", partial_payload_2, base_tenant_context)

    unknown_action_payload = {"user_facebook_id": "fb_usr_123"}
    with pytest.raises(ValueError, match="Unknown: invalid_action_name"):
        execute_action("invalid_action_name", unknown_action_payload, base_tenant_context)

    zero_checkout_payload = {"amount": 0}
    zero_result = execute_action("process_cronocoins_checkout", zero_checkout_payload, base_tenant_context)
    assert zero_result["total_amount"] == "0.00"

    negative_checkout_payload = {"amount": -100.00}
    neg_result = execute_action("process_cronocoins_checkout", negative_checkout_payload, base_tenant_context)
    expected_neg = (decimal.Decimal("-100.00") * decimal.Decimal("1.025")).quantize(decimal.Decimal("0.01"))
    assert neg_result["total_amount"] == str(expected_neg)
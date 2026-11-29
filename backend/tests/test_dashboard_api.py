from vyapari.api import create_app
from vyapari.connectors import Credentials
from vyapari.container import build_container

from .fakes import FakeStt, FakeTts, ScriptedLlm, settings


def test_dashboard_endpoints_return_live_shop_data(tmp_path):
    cfg = settings(tmp_path)
    container = build_container(cfg, llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    from vyapari.db.seed import seed
    seed(container.database)
    client = create_app(container).test_client()

    ov = client.get("/api/dashboard/overview")
    assert ov.status_code == 200
    data = ov.get_json()
    assert data["total_products"] == 8 and data["total_customers"] == 3

    inv = client.get("/api/dashboard/inventory")
    assert inv.status_code == 200 and len(inv.get_json()["products"]) == 8

    cred = client.get("/api/dashboard/credits")
    assert cred.status_code == 200 and len(cred.get_json()["customers"]) == 3

    tx = client.get("/api/dashboard/transactions")
    assert tx.status_code == 200 and "sales" in tx.get_json()


def test_connector_routes_list_connect_disconnect(tmp_path):
    cfg = settings(tmp_path)
    container = build_container(cfg, llm=ScriptedLlm(), stt=FakeStt(), tts=FakeTts())
    client = create_app(container).test_client()

    res = client.get("/api/connectors?user_id=u1")
    assert res.status_code == 200
    slugs = {c["slug"]: c for c in res.get_json()["connectors"]}
    assert "gmail" in slugs and "google_sheets" in slugs
    assert slugs["gmail"]["connected"] is False

    # Manually persist credentials via store and verify list + disconnect
    store = container.connectors._store
    store.save_credentials("u1", "gmail", Credentials(access_token="tok", account_email="u1@gmail.com"))
    res2 = client.get("/api/connectors?user_id=u1")
    slugs2 = {c["slug"]: c for c in res2.get_json()["connectors"]}
    assert slugs2["gmail"]["connected"] is True and slugs2["gmail"]["account_email"] == "u1@gmail.com"

    disc = client.post("/api/connectors/gmail/disconnect", json={"user_id": "u1"})
    assert disc.status_code == 200 and disc.get_json()["disconnected"] is True

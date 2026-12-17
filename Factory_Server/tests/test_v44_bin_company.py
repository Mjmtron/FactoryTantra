def test_bin_and_company(client, H):
    h = H["owner"]
    cid = client.post("/companies", json={"name": "Acme"}, headers=h).json()["id"]
    assert client.post("/companies", json={"name": " ACME "}, headers=h).status_code == 409
    oid = client.post("/orders", json={"order_number": "B1", "company_id": cid}, headers=h).json()["id"]
    assert client.delete(f"/orders/{oid}", headers=h).json()["archived"] is True
    assert [o["id"] for o in client.get("/orders?status=removed", headers=h).json()] == [oid]
    assert client.delete(f"/companies/{cid}", headers=h).json()["archived"] is True
    assert client.post("/orders", json={"order_number": "B2", "company_id": cid}, headers=h).status_code == 409
    assert client.post(f"/orders/{oid}/restore", headers=h).json()["order_number"] == "B1"
    assert client.delete(f"/orders/{oid}?permanent=true", headers=h).json()["deleted"] is True

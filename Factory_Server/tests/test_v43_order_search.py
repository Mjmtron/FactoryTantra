"""v4.3 search inside one order."""
from tests.test_v31_order_flow import F, mk_order  # noqa: F401


def parts(client, hdr, oid, q=""):
    r = client.get(f"/orders/{oid}/overview", headers=hdr, params={"q": q})
    assert r.status_code == 200, r.text
    return r.json()


def test_search_partial_case_insensitive_and_scoped_to_the_order(client, H, F):
    o1, _, c1 = mk_order(client, H, F, number="FT-1", drawings=["BRK-001", "BRK-002", "PLT-100", "PLT-101", "HNG-7"])
    o2, _, c2 = mk_order(client, H, F, number="FT-2", drawings=["BRK-001", "BRK-900", "ZZZ-1", "ZZZ-2", "ZZZ-3"])
    nh = F["w"]["nester_a"][1]
    full = parts(client, nh, o1["id"])
    assert len(full["parts"]) == 5 and full["matched"] == 5
    j = parts(client, nh, o1["id"], "brk")
    assert [p["drawing_number"] for p in j["parts"]] == ["BRK-001", "BRK-002"] and j["matched"] == 2          # partial, any case
    assert [p["drawing_number"] for p in parts(client, nh, o1["id"], "plt-10")["parts"]] == ["PLT-100", "PLT-101"]
    # never returns parts of another order, even for an identical drawing number
    got = parts(client, nh, o1["id"], "BRK-001")["parts"]
    assert len(got) == 1 and got[0]["component_id"] == c1[0]["id"] and got[0]["component_id"] != c2[0]["id"]
    assert parts(client, nh, o1["id"], "BRK-900")["parts"] == []
    assert parts(client, nh, o1["id"], "ZZZ")["matched"] == 0


def test_search_by_name_item_number_and_multiple_words(client, H, F):
    o, _, comps = mk_order(client, H, F, drawings=["A-1", "A-2", "B-1", "B-2", "C-1"])
    nh = F["w"]["nester_a"][1]
    assert [p["name"] for p in parts(client, nh, o["id"], "part 3")["parts"]] == ["Part 3"]                    # part name (+ words are ANDed)
    assert [p["item_no"] for p in parts(client, nh, o["id"], "#4")["parts"]] == [4]                          # item number
    assert [p["drawing_number"] for p in parts(client, nh, o["id"], "b-2")["parts"]] == ["B-2"]
    assert parts(client, nh, o["id"], "   ")["matched"] == 5                                                   # blank = everything
    assert parts(client, nh, o["id"], "%")["matched"] == 0 and parts(client, nh, o["id"], "' or 1=1 --")["matched"] == 0   # no wildcard/SQL tricks
    assert client.get(f"/orders/{o['id']}/overview", headers=nh, params={"q": "x" * 101}).status_code == 422
    assert client.get(f"/orders/{o['id']}/overview", params={"q": "a"}).status_code == 401
    r = client.get(f"/orders/{o['id']}/overview", headers=nh, params={"q": "part", "limit": 2}).json()
    assert len(r["parts"]) == 2 and r["matched"] == 5

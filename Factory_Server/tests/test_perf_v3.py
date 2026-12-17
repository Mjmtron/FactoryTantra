"""V3 performance measurements. Numbers are printed (run with -s) and guarded by generous ceilings so a regression is noticed.
Measured on the development sandbox (1 CPU), not on factory hardware: treat as relative indicators."""
import statistics
import time
import pytest
from tests.test_drawings import make_pdf
from tests.test_integration import mk_worker, setup_factory

N_PDF = 300


def timed(fn, n=1):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = fn()
        ts.append(time.perf_counter() - t)
    return r, statistics.mean(ts) * 1000


def test_pdf_indexing_and_viewer_speed(client, H, tmp_path, capsys):
    root = tmp_path / "Perf"
    for i in range(N_PDF):
        make_pdf(root / f"Cust{i % 10}" / f"PRT-{i:04d}_Rev{chr(65 + i % 3)}.pdf", f"PRT-{i:04d} Bracket SS304 {1 + i % 5} mm Rev {chr(65 + i % 3)}")
    fid = client.post("/drawings/folders", headers=H["admin"], json={"path": str(root)}).json()["id"]
    t = time.perf_counter()
    rep = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    first = time.perf_counter() - t
    assert rep["new"] == N_PDF
    t = time.perf_counter()
    rep2 = client.post("/drawings/scan", headers=H["admin"]).json()[0]
    rescan = time.perf_counter() - t
    assert rep2["unchanged"] == N_PDF and rep2["new"] == 0
    t = time.perf_counter()
    rep3 = client.post("/drawings/scan?full=true", headers=H["admin"]).json()[0]
    full = time.perf_counter() - t
    _, search_ms = timed(lambda: client.get("/drawings", headers=H["admin"], params={"q": "PRT-01"}), 10)
    F = setup_factory(client, H, n_components=1, qty=1, sheets=1)
    f = client.get("/drawings", headers=H["admin"], params={"q": "PRT-0007"}).json()[0]
    client.post("/drawings/links", headers=H["admin"], json={"component_id": F["comps"][0]["id"], "drawing_file_id": f["id"]})
    _, info_ms = timed(lambda: client.get(f"/drawings/components/{F['comps'][0]['id']}/info", headers=H["admin"]), 10)
    _, page_ms = timed(lambda: client.get(f"/drawings/components/{F['comps'][0]['id']}/page/1.png?scale=2.0", headers=H["admin"]), 10)
    with capsys.disabled():
        print(f"\n[perf] index {N_PDF} PDFs: {first:.2f}s ({first / N_PDF * 1000:.1f} ms/file) | rescan unchanged: {rescan * 1000:.0f} ms "
              f"| full re-hash: {full:.2f}s | search: {search_ms:.0f} ms | viewer info: {info_ms:.0f} ms | page render @2x: {page_ms:.0f} ms")
    assert first < 120 and rescan < 10 and search_ms < 1000 and page_ms < 2000


def test_owner_endpoint_response_times(client, H, capsys):
    setup_factory(client, H, n_components=40, qty=20, sheets=5)
    rows = []
    for path in ("/owner/overview", "/owner/bottlenecks", "/owner/delay-risk", "/owner/capacity", "/owner/quality", "/owner/utilisation",
                 "/owner/inventory", "/owner/delivery", "/owner/finance/profitability", "/storage/dashboard", "/storage/db-health",
                 "/workspaces/laser/jobs", "/orders"):
        r, ms = timed(lambda p=path: client.get(p, headers=H["owner"]), 5)
        assert r.status_code == 200, path
        rows.append((path, ms))
    with capsys.disabled():
        print("\n[perf] mean response time over 5 calls, 40-component order:\n" + "\n".join(f"   {p:32s} {ms:7.0f} ms" for p, ms in rows))
    assert all(ms < 3000 for _, ms in rows)

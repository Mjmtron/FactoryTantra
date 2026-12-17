"""v3.0 Storage Guardian: safe clean-up, dashboard, backups, DB health, archiving, permissions."""
import os
import shutil
import time
import zipfile
from pathlib import Path
import pytest
from sqlalchemy import select, text
from app.core.config import get_settings
from app.models import Attachment, Order
from app.services import storage_guardian as sg
from tests.test_integration import setup_factory


@pytest.fixture()
def store(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "storage_dir", str(tmp_path / "storage"))
    for d in ("tmp", "uploads_tmp", "cache", "logs", "backups", "attachments", "drawings"):
        (tmp_path / "storage" / d).mkdir(parents=True)
    return tmp_path / "storage"


def age(p: Path, hours: float):
    t = time.time() - hours * 3600
    os.utime(p, (t, t))


def put(p: Path, data=b"x" * 100, hours=0):
    p.write_bytes(data)
    age(p, hours)
    return p


def test_permissions(client, H):
    assert client.get("/storage/dashboard", headers=H["employee"]).status_code == 403
    assert client.get("/storage/dashboard", headers=H["admin"]).status_code == 200
    assert client.post("/storage/db-maintain", headers=H["admin"]).status_code == 403     # owner only
    assert client.post("/storage/db-maintain", headers=H["owner"]).status_code == 200


def test_dry_run_changes_nothing_then_real_run_deletes_only_safe_old_files(client, H, store, db):
    old_tmp = put(store / "tmp" / "old.tmp", hours=30)
    new_tmp = put(store / "tmp" / "new.tmp", hours=1)
    frag = put(store / "uploads_tmp" / "frag.part", hours=24 * 8)
    new_frag = put(store / "uploads_tmp" / "recent.part", hours=24 * 2)
    log_old = put(store / "logs" / "tantra.log.3", hours=24 * 40)
    log_new = put(store / "logs" / "tantra.log", hours=2)
    protected = [put(store / "backups" / "tantra_20200101_000000.zip", hours=24 * 900),
                 put(store / "drawings" / "keep.pdf", hours=24 * 900), put(store / "attachments" / "a.bin", hours=24 * 900)]
    r = client.post("/storage/cleanup", headers=H["owner"]).json()                           # dry run by default
    assert r["dry_run"] and r["files_deleted"] == 3 and old_tmp.exists() and frag.exists() and log_old.exists()
    r = client.post("/storage/cleanup?dry_run=false", headers=H["owner"]).json()
    assert r["files_deleted"] == 3 and r["bytes_freed"] == 300
    assert not old_tmp.exists() and not frag.exists() and not log_old.exists()
    assert new_tmp.exists() and new_frag.exists() and log_new.exists() and all(p.exists() for p in protected)
    runs = client.get("/storage/runs", headers=H["owner"]).json()
    assert len(runs) == 2 and runs[0]["dry_run"] is False and runs[1]["dry_run"] is True


def test_referenced_file_and_symlink_are_skipped_with_warning(client, H, store, db):
    ref = put(store / "tmp" / "ref.bin", hours=100)
    db.add(Attachment(owner_type="order", owner_id=1, filename="ref.bin", stored_name="ref.bin", size_bytes=100))
    db.commit()
    outside = store.parent / "outside.txt"
    outside.write_text("precious")
    link = store / "tmp" / "link.txt"
    link.symlink_to(outside)
    age(outside, 500)
    r = client.post("/storage/cleanup?dry_run=false", headers=H["owner"]).json()
    assert ref.exists() and outside.exists() and link.is_symlink()
    assert any("still referenced" in w for w in r["warnings"]) and any("symbolic link" in w for w in r["warnings"])


def test_cache_evicts_oldest_beyond_cap_only(client, H, store):
    for i in range(5):
        put(store / "cache" / f"p{i}.png", data=b"y" * 400_000, hours=10 - i)            # 2 MB total, p0 oldest
    assert client.put("/storage/config", headers=H["admin"], json={"cache_max_mb": 1}).status_code == 200
    r = client.post("/storage/cleanup?dry_run=false", headers=H["admin"]).json()
    left = sorted(f.name for f in (store / "cache").iterdir())
    assert r["files_deleted"] == 3 and left == ["p3.png", "p4.png"]                       # newest two fit under 1 MB


def test_config_validation_and_override(client, H, store):
    assert client.put("/storage/config", headers=H["admin"], json={"nonsense": 1}).status_code == 422
    assert client.put("/storage/config", headers=H["admin"], json={"tmp_hours": -5}).status_code == 422
    assert client.put("/storage/config", headers=H["admin"], json={"warn_disk_pct": 150}).status_code == 422
    assert client.put("/storage/config", headers=H["admin"], json={"backup_secondary_dir": "/no/such/dir"}).status_code == 422
    cfg = client.put("/storage/config", headers=H["admin"], json={"tmp_hours": 2, "debug_log_days": 3}).json()
    assert cfg["tmp_hours"] == 2 and cfg["debug_log_days"] == 3
    put(store / "tmp" / "three.tmp", hours=3)
    assert client.post("/storage/cleanup", headers=H["admin"]).json()["files_deleted"] == 1


def test_dashboard_numbers(client, H, store, db):
    put(store / "logs" / "a.log", data=b"l" * 1000)
    put(store / "tmp" / "t.tmp", data=b"t" * 500)
    d = client.get("/storage/dashboard", headers=H["owner"]).json()
    assert d["log_bytes"] == 1000 and d["temporary_bytes"] == 500 and d["database_bytes"] > 0 and d["index_bytes"] > 0
    assert d["total_bytes"] >= d["database_bytes"] + 1500
    assert d["disk"]["total_bytes"] > 0 and d["growth"]["bytes_per_day"] is None and d["growth"]["samples"] <= 1
    assert any("No backups exist" in w for w in d["warnings"]) and any("No separate backup location" in w for w in d["warnings"])
    assert d["last_cleanup"] is None


def test_growth_from_snapshots(client, H, store, db):
    from app.models import StorageSnapshot
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    db.add_all([StorageSnapshot(taken_at=now - timedelta(days=10), total_bytes=1_000_000, detail={}),
                StorageSnapshot(taken_at=now, total_bytes=2_000_000, detail={})])
    db.commit()
    g = client.get("/storage/dashboard", headers=H["owner"]).json()
    assert g["growth"]["bytes_per_day"] == pytest.approx(100_000, rel=0.02)
    assert g["estimated_days_until_disk_full"] is not None


def head_revision():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    return ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()


def make_real_backup(store):
    from scripts.backup import make_backup
    return make_backup(store / "backups", keep=0)


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump not installed")
def test_backup_verify_mirror_and_restore_test(client, H, store, tmp_path, db):
    setup_factory(client, H, n_components=2, qty=3, sheets=2)
    bk = make_real_backup(store)
    v = client.post("/storage/backups/verify", headers=H["admin"], json={"name": bk.name}).json()
    assert v["ok"] and v["deep_checked"]
    sec = tmp_path / "second"
    sec.mkdir()
    assert client.post("/storage/backups/mirror", headers=H["admin"], json={"name": bk.name}).status_code == 422   # not configured
    client.put("/storage/config", headers=H["admin"], json={"backup_secondary_dir": str(sec)})
    m = client.post("/storage/backups/mirror", headers=H["admin"], json={"name": bk.name}).json()
    assert m["mirrored"] and (sec / bk.name).exists()
    r = client.post("/storage/backups/restore-test", headers=H["owner"], json={"name": bk.name}).json()
    assert r["ok"] and r["users"] >= 3 and r["alembic_version"] == head_revision() and r["tables"] > 20
    assert db.execute(text("select count(*) from pg_database where datname like 'tantra_restore_test_%'")).scalar() == 0
    ov = client.get("/storage/backups", headers=H["admin"]).json()
    assert {b["location"] for b in ov["backups"]} == {"primary", "secondary"}
    for bad in ("../x.zip", "tantra_x.txt", "evil.zip"):
        assert client.post("/storage/backups/verify", headers=H["admin"], json={"name": bad}).status_code == 422


def test_corrupt_backup_fails_verification_and_blocks_db_cleanup(client, H, store, monkeypatch):
    bad = store / "backups" / "tantra_20260101_000000.zip"
    bad.write_bytes(b"not a zip")
    assert client.post("/storage/backups/verify", headers=H["admin"], json={"name": bad.name}).json()["ok"] is False
    zf = store / "backups" / "tantra_20260102_000000.zip"
    with zipfile.ZipFile(zf, "w") as z:
        z.writestr("hello.txt", "no dump in here")
    assert client.post("/storage/backups/verify", headers=H["admin"], json={"name": zf.name}).json()["ok"] is False
    r = client.post("/storage/cleanup?dry_run=false", headers=H["owner"]).json()
    assert r["report"]["database_rows"] == {"skipped": True}
    assert any("no verified backup" in w for w in r["warnings"])


def test_retention_never_deletes_the_only_valid_backup(client, H, store, monkeypatch):
    from app.services import retention
    monkeypatch.setattr(get_settings(), "retention_backups_keep", 1)
    good_old = store / "backups" / "tantra_20250101_000000.zip"
    with zipfile.ZipFile(good_old, "w") as z:
        z.writestr("db.dump", "x"); z.writestr("MANIFEST.txt", "m")                       # structurally valid (deep check not run)
    age(good_old, 24 * 300)
    broken = store / "backups" / "tantra_20260101_000000.zip"
    broken.write_bytes(b"junk")
    from app.core.db import SessionLocal
    with SessionLocal() as db:
        res = retention.run_cleanup(db, dry_run=False)
        db.rollback()
    assert good_old.exists() and "backup_prune_warning" in res


def test_db_health_and_maintain(client, H, store):
    h = client.get("/storage/db-health", headers=H["owner"]).json()
    assert h["autovacuum"] == "on" and h["tables"] and "pg_stat_statements" in h["query_performance"]
    m = client.post("/storage/db-maintain", headers=H["owner"]).json()
    assert m["tables_processed"] > 20 and m["failed"] == []


def test_archive_is_reversible_and_keeps_data(client, H, store, db):
    F = setup_factory(client, H, n_components=1, qty=1, sheets=1)
    oid = F["order"]["id"]
    assert client.post(f"/storage/orders/{oid}/archive", headers=H["admin"]).status_code == 409       # not completed
    db.execute(text("update orders set status='completed', updated_at = now() - interval '400 days' where id=:i"), {"i": oid})
    db.commit()
    assert [c["id"] for c in client.get("/storage/archive-candidates", headers=H["admin"]).json()] == [oid]
    assert client.post(f"/storage/orders/{oid}/archive", headers=H["admin"]).status_code == 200
    assert oid not in [o["id"] for o in client.get("/orders", headers=H["owner"]).json()]              # hidden by default
    assert oid in [o["id"] for o in client.get("/orders?archived=all", headers=H["owner"]).json()]     # still searchable
    assert [o["id"] for o in client.get("/orders?archived=only", headers=H["owner"]).json()] == [oid]
    assert client.get(f"/orders/{oid}", headers=H["owner"]).status_code == 200                         # record intact
    assert client.post(f"/storage/orders/{oid}/unarchive", headers=H["admin"]).status_code == 200
    assert oid in [o["id"] for o in client.get("/orders", headers=H["owner"]).json()]
    acts = {l["action"] for l in client.get("/audit", headers=H["owner"]).json()}
    assert {"storage.archive_order", "storage.unarchive_order"} <= acts


def test_duplicate_report(client, H, store, db):
    from tests.test_drawings import make_pdf
    root = store.parent / "Drw"
    make_pdf(root / "A" / "x.pdf", "same")
    shutil.copy(root / "A" / "x.pdf", root / "B_x.pdf") if False else None
    (root / "B").mkdir()
    shutil.copy(root / "A" / "x.pdf", root / "B" / "x.pdf")
    client.post("/drawings/folders", headers=H["admin"], json={"path": str(root)})
    client.post("/drawings/scan", headers=H["admin"])
    d = client.get("/storage/duplicates", headers=H["owner"]).json()
    g = [x for x in d["groups"] if x["kind"] == "drawing"]
    assert len(g) == 1 and g[0]["copies"] == 2 and d["reclaimable_bytes"] >= g[0]["bytes_each"]
    assert (root / "A" / "x.pdf").exists() and (root / "B" / "x.pdf").exists()            # nothing deleted


def test_migration_0013_roundtrip(client, H):
    from alembic import command
    from alembic.config import Config
    from app.core.db import engine
    cfg = Config("alembic.ini")
    command.downgrade(cfg, "0012")
    with engine.begin() as c:
        assert c.execute(text("select to_regclass('cleanup_runs')")).scalar() is None
        assert c.execute(text("select count(*) from users")).scalar() >= 3
    command.upgrade(cfg, "head")


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump not installed")
def test_backup_script_verifies_mirrors_and_keeps_old_ones_on_failure(client, H, store, tmp_path, monkeypatch):
    from scripts import backup as bk
    sec = tmp_path / "second"
    sec.mkdir()
    monkeypatch.setenv("BACKUP_SECONDARY_DIR", str(sec))
    first = bk.make_backup(store / "backups", keep=5)
    assert first.exists() and (sec / first.name).exists()                                   # mirrored copy exists and verified
    # a broken verification must stop pruning and exit non-zero, keeping the older backup
    monkeypatch.setattr("app.services.storage_guardian.verify_backup", lambda *a, **k: {"ok": False, "problems": ["simulated"]})
    time.sleep(1.1)
    with pytest.raises(SystemExit) as e:
        bk.make_backup(store / "backups", keep=1)
    assert "FAILED verification" in str(e.value) and first.exists()


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump not installed")
def test_upgrade_rehearsal_leaves_live_database_alone_and_keeps_every_row(client, H, store, db):
    from alembic import command
    from alembic.config import Config
    from app.core.db import engine
    from scripts.upgrade_rehearsal import rehearse
    setup_factory(client, H, n_components=3, qty=5, sheets=2)
    cfg = Config("alembic.ini")
    db.close()
    command.downgrade(cfg, "0010")                           # simulate a V2.3 database with real production data
    try:
        rep = rehearse()
        assert rep["ok"], rep["problems"]
        assert rep["live_before"]["_revision"] == "0010" and rep["copy_after_upgrade"]["_revision"] == head_revision()
        assert rep["live_unchanged"] and rep["live_before"]["components"] == 3 == rep["copy_after_upgrade"]["components"]
        with engine.begin() as c:                            # the live database is STILL at 0010
            assert c.execute(text("select version_num from alembic_version")).scalar() == "0010"
            assert c.execute(text("select count(*) from pg_database where datname like 'tantra_rehearsal_%'")).scalar() == 0
    finally:
        command.upgrade(cfg, "head")

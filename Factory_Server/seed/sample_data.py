"""OPTIONAL demo data for testing (kept separate from the real system defaults).
    python -m seed.sample_data            # adds departments, machines, materials, stock, demo staff, one demo order
All demo accounts use password 'Demo@12345' - delete or deactivate them before real use."""
from datetime import date, timedelta
from decimal import Decimal
from sqlalchemy import select
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import (Company, Component, Department, DepartmentProcess, Employee, InventoryCategory, InventoryItem,
                        JobTitle, JobTitleProcess, Machine, Material, Order, Process, Role, Suborder, User)
from app.services import inventory as inv
from app.services import workflow as wf
from app.services.bootstrap import seed_defaults

PASSWORD = "Demo@12345"
DEPTS = {"Design": ["Designing", "Nesting", "Programming"], "Laser": ["Laser Cutting"], "Bending": ["Bending"],
         "Finishing": ["Buffing", "Cleaning"], "Dispatch": ["Packaging", "Dispatching"]}
STAFF = [("admin1", "Anita Admin", "admin", None, None), ("sup_laser", "Sunil Laser", "employee", "Laser", None),
         ("designer1", "Divya Designer", "employee", "Design", "Designer"), ("designer2", "Dinesh Designer", "employee", "Design", "Designer"),
         ("laser1", "Lakshman Laser", "employee", "Laser", "Laser Operator"), ("bender1", "Bhaskar Bender", "employee", "Bending", "Bender"),
         ("buffer1", "Bina Buffer", "employee", "Finishing", "Buffer"), ("packer1", "Pooja Packer", "employee", "Dispatch", "Packer")]
# job title -> stages its holders can perform (used by automatic job assignment)
TITLES = {"Designer": ["Designing", "Nesting", "Programming"], "Laser Operator": ["Laser Cutting"], "Bender": ["Bending"],
          "Buffer": ["Buffing", "Cleaning"], "Packer": ["Packaging", "Dispatching"]}
MATERIALS = [("SS304", "304", "7.93"), ("SS316", "316", "7.98"), ("Mild Steel", "IS2062", "7.85"),
             ("Aluminium", "5052", "2.68"), ("Galvanized Steel", "GI", "7.85")]


def main():
    with SessionLocal() as db:
        seed_defaults(db)
        depts = {}
        for n, procs in DEPTS.items():
            d = db.scalar(select(Department).where(Department.name == n)) or Department(name=n)
            db.add(d); db.flush(); depts[n] = d
            for pn in procs:
                p = db.scalar(select(Process).where(Process.name == pn))
                if p and not db.get(DepartmentProcess, (d.id, p.id)):
                    db.add(DepartmentProcess(department_id=d.id, process_id=p.id))
        titles = {}
        for tn, stages in TITLES.items():
            jt = db.scalar(select(JobTitle).where(JobTitle.name == tn)) or JobTitle(name=tn)
            db.add(jt); db.flush(); titles[tn] = jt
            for sn in stages:
                p = db.scalar(select(Process).where(Process.name == sn))
                if p and not db.get(JobTitleProcess, (jt.id, p.id)):
                    db.add(JobTitleProcess(job_title_id=jt.id, process_id=p.id))
        for username, full, role, dept, title in STAFF:
            if not db.scalar(select(User).where(User.username == username)):
                r = db.scalar(select(Role).where(Role.name == role))
                u = User(username=username, password_hash=hash_password(PASSWORD), full_name=full, role_id=r.id)
                u.employee = Employee(department_id=depts[dept].id if dept else None,
                                      job_title_id=titles[title].id if title else None)
                db.add(u)
        for n, cat in (("Laser Cutting Machine 1", "Laser"), ("Laser Cutting Machine 2", "Laser"),
                       ("Bending Machine 1", "Bending"), ("Buffing Machine 1", "Buffing")):
            if not db.scalar(select(Machine).where(Machine.name == n)):
                db.add(Machine(name=n, category=cat))
        mats = {}
        for n, g, dens in MATERIALS:
            m = db.scalar(select(Material).where(Material.name == n)) or Material(name=n, grade=g, density_g_cm3=Decimal(dens))
            db.add(m); db.flush(); mats[n] = m
        sheets = db.scalar(select(InventoryCategory).where(InventoryCategory.name == "Sheets"))
        if not db.scalar(select(InventoryItem).where(InventoryItem.name == "SS304 2.0mm 2500x1250")):
            for mn, th, qty, mn_stock in (("SS304", 2, 40, 10), ("SS304", 3, 25, 8), ("Mild Steel", 3, 30, 10)):
                it = InventoryItem(category_id=sheets.id, name=f"{mn} {th}.0mm 2500x1250",
                                   material_id=mats[mn].id, thickness_mm=th, length_mm=2500, width_mm=1250,
                                   quantity=0, weight_kg=0, reserved_quantity=0, unit="sheet", storage_location="Rack A",
                                   min_stock=mn_stock)
                db.add(it); db.flush()
                inv.post_transaction(db, it.id, "add", qty, note="Demo opening stock")
        if not db.scalar(select(Order).where(Order.order_number == "DEMO-001")):
            co = Company(name="Demo Engineering Pvt Ltd", contact_person="Mr. Rao", contact_details="demo@example.com")
            db.add(co); db.flush()
            o = Order(order_number="DEMO-001", company_id=co.id, expected_delivery=date.today() + timedelta(days=14), priority=2)
            db.add(o); db.flush()
            s = Suborder(order_id=o.id, suborder_number="DEMO-001-A"); db.add(s); db.flush()
            for i in range(1, 6):
                c = Component(suborder_id=s.id, name=f"Demo Bracket {i}", drawing_number=f"DEMO-{i:03d}",
                              material_id=mats["SS304"].id, thickness_mm=3, length_mm=600, width_mm=300, required_qty=20 * i,
                              delivery_date=o.expected_delivery)
                db.add(c); db.flush()
                wf.build_default_workflow(db, c)
        db.commit()
        print(f"Demo data ready. Demo logins use password '{PASSWORD}' (admin1, sup_laser, designer1, laser1, ...).")


if __name__ == "__main__":
    main()

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, JSONResponse
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.models import User
from app.services.audit import audit
from app.services.importer import export_orders_xlsx, run_import, run_update, template_xlsx

router = APIRouter(prefix="/import", tags=["import"])


@router.get("/template")
def template(_=Depends(require("orders.import"))):
    return Response(template_xlsx(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="import_template.xlsx"'})


@router.post("/orders")
async def import_orders(file: UploadFile = File(...), dry_run: bool = Form(False),
                        create_missing_companies: bool = Form(False), db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(require("orders.import", "orders.write"))):
    name = (file.filename or "").lower()
    if not name.endswith((".xlsx", ".csv")):
        raise HTTPException(415, "Upload an .xlsx or .csv file")
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Import file larger than 10 MB")
    res = run_import(db, user, name, data, dry_run, create_missing_companies)
    if not res["ok"]:
        db.rollback()
        return JSONResponse(res, status_code=422)
    if not dry_run:
        audit(db, user, "order.import", "order", "", res["imported"])
    return res


@router.get("/export")
def export_orders(order_id: int | None = None, db: Session = Depends(get_db, scope="function"), _=Depends(require("orders.import"))):
    """Download current orders/components as Excel (with component_id) - edit it, then upload to /import/orders/update."""
    return Response(export_orders_xlsx(db, order_id), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="orders_export.xlsx"'})


@router.post("/orders/update")
async def update_orders(file: UploadFile = File(...), dry_run: bool = Form(False), db: Session = Depends(get_db, scope="function"),
                        user: User = Depends(require("orders.import", "orders.write"))):
    """Bulk UPDATE of existing orders/components (and adding components) from Excel/CSV. All-or-nothing; blank cells mean 'unchanged'."""
    name = (file.filename or "").lower()
    if not name.endswith((".xlsx", ".csv")):
        raise HTTPException(415, "Upload an .xlsx or .csv file")
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Import file larger than 10 MB")
    res = run_update(db, user, name, data, dry_run)
    if not res["ok"]:
        db.rollback()
        return JSONResponse(res, status_code=422)
    if not dry_run:
        audit(db, user, "order.bulk_update", "order", "", res["summary"])
    return res

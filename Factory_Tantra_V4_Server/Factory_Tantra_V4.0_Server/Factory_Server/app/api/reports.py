from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.api.deps import require
from app.core.db import get_db
from app.services import reports as R

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("")
def list_reports(_=Depends(require("reports.read"))):
    return sorted(R.BUILDERS)


@router.get("/{kind}")
def report(kind: str, format: str = "json", date_from: date | None = None, date_to: date | None = None,
           company_id: int | None = None, department_id: int | None = None, db: Session = Depends(get_db, scope="function"),
           _=Depends(require("reports.read"))):
    if kind not in R.BUILDERS:
        raise HTTPException(404, f"Unknown report. Available: {', '.join(sorted(R.BUILDERS))}")
    if format not in ("json", "xlsx", "pdf"):
        raise HTTPException(422, "format must be json, xlsx or pdf")
    rep = R.BUILDERS[kind](db, d_from=date_from, d_to=date_to, company_id=company_id, department_id=department_id)
    if format == "json":
        return rep
    if format == "xlsx":
        return Response(R.to_xlsx(rep), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{kind}.xlsx"'})
    return Response(R.to_pdf(rep), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{kind}.pdf"'})

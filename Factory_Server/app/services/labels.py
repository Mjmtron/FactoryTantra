"""v3.1 QR cutout labels: ONE label per part (drawing entry) per order - quantity never decides how many labels exist.

IDENTITY   every part of an order gets one PartLabel row with an unguessable random token (96 bits, base32). The QR text is
           TANTRA:L:<TOKEN>. The token is not derived from, and does not contain, any database id; A001 in another order is a
           different part and has a different token. Regenerating the PDF re-prints the SAME tokens (print_count grows) - a label
           already stuck on a container never becomes invalid. Old TANTRA:C:<id> stickers keep working (insights.scan).
DUPLICATES when two parts of one order carry the same drawing number, nothing is merged silently: the caller must decide
           (duplicate_policy ask -> 409 listing them | separate -> one label each | merge -> one shared label, the others alias it).
LAYOUT     85.6 x 54 mm ID-card labels on A4: the grid is calculated from the real label size and a printer-safe margin; the
           orientation with more labels wins (portrait 2 x 5 = 10 per sheet). Light crop guides, no label is ever split.
QR         drawn as VECTOR modules (crisp at any printer resolution), error correction Q, quiet zone of 2 modules,
           alphanumeric mode (uppercase token) so the symbol stays small and the modules large (~1.4 mm).
"""
import base64
import io
import re
import secrets
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Component, Order, PartLabel, Suborder, User
from app.services.audit import audit

LABEL_W_MM, LABEL_H_MM = 85.6, 54.0
PAGE_MARGIN_MM = 8.0          # printer-safe minimum (most office printers need 4-6 mm)
POLICIES = ("ask", "separate", "merge")
PREFIX = "TANTRA:L:"


def new_token() -> str:
    return base64.b32encode(secrets.token_bytes(12)).decode().rstrip("=")      # 20 chars A-Z2-7


def qr_text(token: str) -> str:
    return PREFIX + token


def parse_code(code: str) -> str | None:
    c = (code or "").strip()
    if c.upper().startswith(PREFIX):
        t = c[len(PREFIX):].strip().upper()
        return t if re.fullmatch(r"[A-Z2-7]{20}", t) else None
    return None


def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _natural(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s or "")]


def order_components(db: Session, order: Order) -> list[Component]:
    comps = list(db.scalars(select(Component).join(Suborder).where(Suborder.order_id == order.id, Component.lifecycle != "cancelled")).unique())
    return sorted(comps, key=lambda c: (c.suborder_id, _natural(c.drawing_number or c.part_number or c.name), c.id))


def duplicate_groups(comps: list[Component]) -> list[list[Component]]:
    groups: dict[str, list[Component]] = {}
    for c in comps:
        k = _norm(c.drawing_number)
        if k:
            groups.setdefault(k, []).append(c)
    return [g for g in groups.values() if len(g) > 1]


def ensure_labels(db: Session, order: Order, user: User | None, policy: str = "ask") -> dict:
    """Create the missing labels of an order (existing ones are reused untouched). -> {labels:[PartLabel], printable:[PartLabel], created, reused}"""
    if policy not in POLICIES:
        raise HTTPException(422, f"duplicate_policy must be one of {list(POLICIES)}")
    if order.status in ("removed",):
        raise HTTPException(409, "This order was removed")
    comps = order_components(db, order)
    if not comps:
        raise HTTPException(409, "This order has no active parts, so there is nothing to label")
    existing = {l.component_id: l for l in db.scalars(select(PartLabel).where(PartLabel.order_id == order.id))}
    dups = duplicate_groups(comps)
    undecided = [g for g in dups if any(c.id not in existing for c in g)]
    if undecided and policy == "ask":
        raise HTTPException(409, {
            "message": "The same drawing number appears more than once in this order. Choose whether they are different parts "
                       "(one label each) or one part (one shared label) - nothing is merged without your confirmation.",
            "code": "duplicate_drawing_numbers",
            "duplicates": [{"drawing_number": g[0].drawing_number,
                            "parts": [{"component_id": c.id, "name": c.name, "sub_order": c.suborder.suborder_number,
                                       "quantity": c.required_qty, "has_label": c.id in existing} for c in g]} for g in undecided]})
    merge_primary: dict[int, Component] = {}
    if policy == "merge":
        for g in undecided:
            for c in g[1:]:
                merge_primary[c.id] = g[0]
    created = 0
    for c in comps:
        if c.id in existing:
            continue
        prim = merge_primary.get(c.id)
        row = PartLabel(order_id=order.id, component_id=c.id, token=new_token(), created_by=user.id if user else None,
                        alias_of_id=existing[prim.id].id if prim is not None and prim.id in existing else None)
        if prim is not None and prim.id not in existing:       # primary not created yet in this loop pass: create in order below
            raise HTTPException(500, "label ordering error")     # unreachable: comps are processed in order and g[0] comes first
        db.add(row)
        db.flush()
        existing[c.id] = row
        created += 1
    db.flush()
    labels = [existing[c.id] for c in comps]
    printable = [l for l in labels if l.alias_of_id is None]
    if created and user:
        audit(db, user, "labels.create", "order", order.id, {"created": created, "policy": policy})
    return {"labels": labels, "printable": printable, "created": created, "reused": len(labels) - created, "components": comps}


def label_data(db: Session, order: Order, comp: Component, label: PartLabel) -> dict:
    due = comp.delivery_date or comp.suborder.delivery_date or order.expected_delivery
    mat = comp.material.name if comp.material else ""
    thick = f"{comp.thickness_mm.normalize():f} mm" if comp.thickness_mm else ""
    return {"company": order.company.name if order.company else "", "order_number": order.order_number, "delivery": due,
            "drawing": comp.drawing_number or comp.part_number or "-", "part": comp.name or "", "material": mat, "thickness": thick,
            "quantity": comp.required_qty, "code": qr_text(label.token), "sub_order": comp.suborder.suborder_number}


# ------------------------------------------------------------------------------------------------- layout & PDF
def grid(page_w: float, page_h: float, margin: float = PAGE_MARGIN_MM) -> dict:
    cols, rows = int((page_w - 2 * margin) // LABEL_W_MM), int((page_h - 2 * margin) // LABEL_H_MM)
    return {"cols": cols, "rows": rows, "per_page": cols * rows,
            "x0": (page_w - cols * LABEL_W_MM) / 2, "y0": (page_h - rows * LABEL_H_MM) / 2}


def best_page() -> tuple[str, float, float, dict]:
    p, l = grid(210, 297), grid(297, 210)
    return ("portrait", 210, 297, p) if p["per_page"] >= l["per_page"] else ("landscape", 297, 210, l)


def _safe(text: str) -> str:
    """Built-in PDF fonts are Latin-1: anything else is replaced by '?' instead of crashing or printing boxes."""
    return (text or "").encode("latin-1", "replace").decode("latin-1")


def _fit(c, text: str, font: str, size: float, max_w: float, min_size: float = 6.0) -> float:
    from reportlab.pdfbase.pdfmetrics import stringWidth
    while size > min_size and stringWidth(text, font, size) > max_w:
        size -= 0.5
    return size


def _wrap(text: str, font: str, size: float, max_w: float, lines: int) -> list[str]:
    from reportlab.pdfbase.pdfmetrics import stringWidth
    words, out, cur = text.split(), [], ""
    for w in words:
        t = f"{cur} {w}".strip()
        if stringWidth(t, font, size) <= max_w:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
        if len(out) == lines:
            break
    if cur and len(out) < lines:
        out.append(cur)
    if len(out) == lines and " ".join(out) != text:
        last = out[-1]
        while last and stringWidth(last + "...", font, size) > max_w:
            last = last[:-1]
        out[-1] = last + "..."
    return out


def draw_qr(c, text: str, x: float, y: float, size: float) -> int:
    """Vector QR with a 2-module quiet zone inside `size` (points). Returns the number of modules per side."""
    import segno
    q = segno.make(text, error="q", micro=False, boost_error=False)
    border = 2
    n = q.symbol_size(border=0)[0]
    mod = size / (n + 2 * border)
    c.setFillColorRGB(1, 1, 1)
    c.rect(x, y, size, size, stroke=0, fill=1)
    c.setFillColorRGB(0, 0, 0)
    for r, row in enumerate(q.matrix):
        run = None
        for col, bit in enumerate(list(row) + [0]):
            if bit and run is None:
                run = col
            elif not bit and run is not None:
                c.rect(x + (border + run) * mod - 0.02, y + size - (border + r + 1) * mod - 0.02, (col - run) * mod + 0.04, mod + 0.04, stroke=0, fill=1)
                run = None
    return n


def _draw_label(c, d: dict, x: float, y: float) -> None:
    """x, y = lower-left corner (points) of one 85.6 x 54 mm label."""
    from reportlab.lib.units import mm
    from reportlab.lib.colors import Color, black, white
    W, H = LABEL_W_MM * mm, LABEL_H_MM * mm
    hdr = 10 * mm
    c.setFillColor(black)
    c.rect(x, y + H - hdr, W, hdr, stroke=0, fill=1)
    company = _safe(d["company"]).upper() or "FACTORY TANTRA"
    c.setFillColor(white)
    sz = _fit(c, company, "Helvetica-Bold", 12, W - 8 * mm, 6.5)
    c.setFont("Helvetica-Bold", sz)
    c.drawString(x + 4 * mm, y + H - hdr + (hdr - sz * 0.72) / 2, company)
    c.setFillColor(black)
    left, text_w = x + 4 * mm, 42 * mm
    grey = Color(0.35, 0.35, 0.35)

    def caption(txt, yy):
        c.setFillColor(grey)
        c.setFont("Helvetica", 5.5)
        c.drawString(left, yy, txt)
        c.setFillColor(black)

    top = y + H - hdr - 3.6 * mm
    caption("ORDER", top)
    order = _safe(d["order_number"])
    c.setFont("Helvetica-Bold", _fit(c, order, "Helvetica-Bold", 11, text_w / 1.0, 7))
    c.drawString(left, top - 4.2 * mm, order)
    caption("DELIVERY", top - 7.6 * mm)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(left, top - 11.4 * mm, d["delivery"].strftime("%d %b %Y") if d["delivery"] else "not set")
    caption("DRAWING NO.", top - 15.4 * mm)
    dn = _safe(d["drawing"])
    sz = _fit(c, dn, "Helvetica-Bold", 20, text_w, 9)
    c.setFont("Helvetica-Bold", sz)
    c.drawString(left, top - 15.4 * mm - 1.2 * mm - sz * 0.8 / 2.835 * 1.0 * mm / mm * 0.9, dn)
    # part name (max 2 lines) and the small optional line at the bottom
    pn = _safe(d["part"])
    if pn and _norm(pn) != _norm(d["drawing"]):
        c.setFont("Helvetica", 7)
        for i, ln in enumerate(_wrap(pn, "Helvetica", 7, text_w, 2)):
            c.drawString(left, y + 11.2 * mm - i * 3 * mm, ln)
    opt = " | ".join(t for t in (f"Qty {d['quantity']}", _safe(d["material"]), _safe(d["thickness"])) if t)
    c.setFillColor(grey)
    c.setFont("Helvetica", 6.5)
    c.drawString(left, y + 3.2 * mm, opt)
    c.setFillColor(black)
    # QR: right column, as large as the card allows
    qsz = 36 * mm
    qx = x + W - qsz - 2.5 * mm
    qy = y + (H - hdr - qsz) / 2 + 0.5 * mm
    draw_qr(c, d["code"], qx, qy, qsz)
    c.setFont("Helvetica", 4.8)
    c.setFillColor(grey)
    c.drawCentredString(qx + qsz / 2, y + 1.6 * mm, "Scan with Factory Tantra")
    c.setFillColor(black)


def render_pdf(labels: list[dict], title: str = "Cutout labels") -> tuple[bytes, dict]:
    from reportlab.lib.units import mm
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    orient, pw, ph, g = best_page()
    per = g["per_page"]
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(pw * mm, ph * mm), pageCompression=1)
    c.setTitle(_safe(title))
    c.setAuthor("Factory Tantra")
    pages = max((len(labels) + per - 1) // per, 1)
    for p in range(pages):
        chunk = labels[p * per:(p + 1) * per]
        # crop guides: hairlines along every cut, running 3 mm past the grid so they stay visible on a full sheet
        c.setStrokeColor(Color(0.6, 0.6, 0.6))
        c.setLineWidth(0.25)
        x0, y0 = g["x0"] * mm, g["y0"] * mm
        for i in range(g["cols"] + 1):
            xx = x0 + i * LABEL_W_MM * mm
            c.line(xx, y0 - 3 * mm, xx, y0 + g["rows"] * LABEL_H_MM * mm + 3 * mm)
        for j in range(g["rows"] + 1):
            yy = y0 + j * LABEL_H_MM * mm
            c.line(x0 - 3 * mm, yy, x0 + g["cols"] * LABEL_W_MM * mm + 3 * mm, yy)
        for k, d in enumerate(chunk):
            r, col = divmod(k, g["cols"])
            _draw_label(c, d, x0 + col * LABEL_W_MM * mm, y0 + (g["rows"] - 1 - r) * LABEL_H_MM * mm)
        c.setFont("Helvetica", 6)
        c.setFillColor(Color(0.4, 0.4, 0.4))
        c.drawString(x0, 4 * mm, _safe(f"{title}  |  page {p + 1} of {pages}  |  cut along the grey lines"))
        c.showPage()
    c.save()
    return buf.getvalue(), {"orientation": orient, "labels_per_page": per, "pages": pages, "cols": g["cols"], "rows": g["rows"],
                            "label_mm": [LABEL_W_MM, LABEL_H_MM]}


def build_pdf(db: Session, order: Order, user: User | None, policy: str = "ask") -> tuple[bytes, dict]:
    res = ensure_labels(db, order, user, policy)
    by_comp = {c.id: c for c in res["components"]}
    data = [label_data(db, order, by_comp[l.component_id], l) for l in res["printable"]]
    pdf, meta = render_pdf(data, f"{order.company.name if order.company else ''} - Order {order.order_number} - cutout labels")
    now = datetime.now(timezone.utc)
    for l in res["printable"]:
        l.print_count += 1
        l.last_printed_at = now
    if user:
        audit(db, user, "labels.print", "order", order.id, {"labels": len(data), "created": res["created"], **meta})
    meta.update({"labels": len(data), "created": res["created"], "reused": res["reused"], "merged": len(res["labels"]) - len(data)})
    return pdf, meta


def find_label(db: Session, token: str) -> PartLabel | None:
    return db.scalar(select(PartLabel).where(PartLabel.token == token))

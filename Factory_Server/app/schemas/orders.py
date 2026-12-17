from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    contact_person: str = ""
    contact_details: str = ""
    address: str = ""
    notes: str = ""


class CompanyPatch(BaseModel):
    name: str | None = None
    contact_person: str | None = None
    contact_details: str | None = None
    address: str | None = None
    notes: str | None = None
    is_active: bool | None = None


class OrderIn(BaseModel):
    order_number: str = Field(min_length=1, max_length=50)
    company_id: int
    received_date: date | None = None
    expected_delivery: date | None = None
    priority: int = Field(default=4, ge=1, le=4)
    category: str = ""
    description: str = ""
    drawing_folder: str = Field(default="", max_length=1000)   # V4.2: optional - the folder holding this order's PDFs (can also be set later)


class OrderPatch(BaseModel):
    expected_delivery: date | None = None
    priority: int | None = Field(default=None, ge=1, le=4)
    category: str | None = None
    description: str | None = None
    status: str | None = Field(default=None, pattern="^(open|in_progress|completed|cancelled)$")


class SuborderIn(BaseModel):
    suborder_number: str = Field(min_length=1, max_length=60)
    delivery_date: date | None = None
    priority: int = Field(default=4, ge=1, le=4)
    description: str = ""


class SuborderPatch(BaseModel):
    delivery_date: date | None = None
    priority: int | None = Field(default=None, ge=1, le=4)
    description: str | None = None


class ComponentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    drawing_number: str = ""
    pdf_name: str = Field(default="", max_length=300)
    material_id: int | None = None
    thickness_mm: Decimal | None = Field(default=None, gt=0)
    length_mm: Decimal | None = Field(default=None, gt=0)
    width_mm: Decimal | None = Field(default=None, gt=0)
    required_qty: int = Field(gt=0)
    delivery_date: date | None = None
    priority: int = Field(default=4, ge=1, le=4)
    process_ids: list[int] | None = None  # None = default workflow; list = custom workflow for this component
    template_id: int | None = None        # copy the steps of a manufacturing process template (wins over process_ids)
    bending_required: bool | None = None  # v3.1: None = whatever the default workflow / template gives; True/False = decide for THIS part


class ComponentPatch(BaseModel):
    name: str | None = None
    drawing_number: str | None = None
    pdf_name: str | None = Field(default=None, max_length=300)
    material_id: int | None = None
    thickness_mm: Decimal | None = Field(default=None, gt=0)
    length_mm: Decimal | None = Field(default=None, gt=0)
    width_mm: Decimal | None = Field(default=None, gt=0)
    required_qty: int | None = Field(default=None, gt=0)
    delivery_date: date | None = None
    priority: int | None = Field(default=None, ge=1, le=4)


class DuplicateIn(BaseModel):
    new_order_number: str = Field(min_length=1, max_length=50)
    company_id: int | None = None  # default: same company
    expected_delivery: date | None = None
    received_date: date | None = None
    quantity_multiplier: Decimal | None = Field(default=None, gt=0)  # e.g. 2 = double every quantity
    quantity_overrides: dict[str, int] = {}  # {"<source component id>": new qty}
    date_shift_days: int | None = None  # shift suborder/component delivery dates by N days
    include_workflow: bool = True


class AddStepIn(BaseModel):
    process_id: int
    after_step_id: int | None = None


class ReorderIn(BaseModel):
    ordered_step_ids: list[int]


class EnableIn(BaseModel):
    enabled: bool


class OverrideIn(BaseModel):
    reason: str = Field(min_length=3)


class ReserveIn(BaseModel):
    utilization: Decimal = Field(default=Decimal("0.75"), gt=0, le=1)  # nesting yield used for the estimate
    dry_run: bool = False


class RequirementIn(BaseModel):
    requirement: str          # required | not_required | skipped
    reason: str = ""


class BendingIn(BaseModel):
    required: bool
    reason: str = Field(default="", max_length=300)

from datetime import date
from decimal import Decimal
from pydantic import BaseModel, Field


class MaterialIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    grade: str = ""
    family: str = Field(default="", max_length=50)
    density_g_cm3: Decimal = Field(default=Decimal("7.85"), gt=0, le=25)
    min_thickness_mm: Decimal | None = Field(default=None, gt=0, le=500)
    max_thickness_mm: Decimal | None = Field(default=None, gt=0, le=500)


class MaterialPatch(BaseModel):
    name: str | None = None
    grade: str | None = None
    family: str | None = Field(default=None, max_length=50)
    density_g_cm3: Decimal | None = Field(default=None, gt=0, le=25)
    min_thickness_mm: Decimal | None = Field(default=None, gt=0, le=500)
    max_thickness_mm: Decimal | None = Field(default=None, gt=0, le=500)
    is_active: bool | None = None


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    tracks_sheets: bool = False


class ProcessIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    default_sequence: int | None = None
    is_optional: bool = False
    is_default: bool = True
    requires_machine: bool = False
    consumes_material: bool = False
    is_final: bool = False
    complexity: int = Field(default=1, ge=1, le=10)
    std_minutes_per_piece: float = Field(default=1.0, gt=0, le=10000)
    config: dict = {}
    department_ids: list[int] = []


class ProcessPatch(BaseModel):
    name: str | None = None
    default_sequence: int | None = None
    is_enabled: bool | None = None
    is_optional: bool | None = None
    is_default: bool | None = None
    requires_machine: bool | None = None
    consumes_material: bool | None = None
    is_final: bool | None = None
    complexity: int | None = Field(default=None, ge=1, le=10)
    std_minutes_per_piece: float | None = Field(default=None, gt=0, le=10000)
    config: dict | None = None
    department_ids: list[int] | None = None


class MachineIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = ""
    department_id: int | None = None


class MachineStatusIn(BaseModel):
    status: str = Field(pattern="^(operational|faulty|maintenance|idle)$")
    reason: str = ""


class MaintenanceIn(BaseModel):
    description: str = Field(min_length=1)


class FaultReportIn(BaseModel):
    reason: str = Field(min_length=3)


class InventoryItemIn(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=150)
    material_id: int | None = None
    thickness_mm: Decimal | None = Field(default=None, gt=0)
    length_mm: Decimal | None = Field(default=None, gt=0)
    width_mm: Decimal | None = Field(default=None, gt=0)
    unit: str = "sheet"
    storage_location: str = ""
    min_stock: Decimal = Field(default=Decimal(0), ge=0)
    opening_quantity: Decimal = Field(default=Decimal(0), ge=0)  # recorded as an 'add' transaction, never set directly
    opening_weight_kg: Decimal | None = Field(default=None, ge=0)


class InventoryItemPatch(BaseModel):
    name: str | None = None
    unit: str | None = None
    min_stock: Decimal | None = Field(default=None, ge=0)
    # NOTE: quantity/weight/reserved are deliberately NOT patchable. Use /inventory/{id}/transactions.


class StockOpIn(BaseModel):
    kind: str = Field(pattern="^(add|remove|reserve|release|damage|scrap|consume)$")
    quantity: Decimal = Field(gt=0)
    weight_kg: Decimal | None = Field(default=None, ge=0)
    note: str = ""
    client_op_id: str | None = Field(default=None, max_length=64)


class TransferIn(BaseModel):
    to_location: str = Field(min_length=1, max_length=100)
    quantity: Decimal = Field(gt=0)
    note: str = ""
    client_op_id: str | None = Field(default=None, max_length=64)

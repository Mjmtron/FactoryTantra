from pydantic import BaseModel, Field


class AssignIn(BaseModel):
    assignee_id: int | None = None
    machine_id: int | None = None
    override_reason: str | None = None     # v2.3: required to give restricted work to someone below the skill bar


class ProgressIn(BaseModel):
    completed: int = 0
    rejected: int = Field(default=0, ge=0)
    rework: int = 0  # signed: + sends pieces to rework, - marks rework resolved
    rejection_mode: str = Field(default="remake", pattern="^(subtract|remake)$")
    note: str = ""
    machine_id: int | None = None
    override_overproduction: bool = False
    client_op_id: str | None = Field(default=None, max_length=64)


class BulkItem(ProgressIn):
    step_id: int


class BulkIn(BaseModel):
    items: list[BulkItem] = Field(min_length=1, max_length=200)
    atomic: bool = True


class HoldIn(BaseModel):
    on: bool = True
    reason: str = ""


class BlockIn(BaseModel):
    blocked: bool = True
    reason: str = ""


class IssueIn(BaseModel):
    kind: str = Field(default="other", pattern="^(quality|material|drawing|safety|other)$")
    description: str = Field(min_length=3)


class SyncOp(BaseModel):
    client_op_id: str = Field(min_length=4, max_length=64)
    type: str = Field(pattern="^(progress|start|issue)$")
    task_id: int
    data: dict = {}


class SyncBatchIn(BaseModel):
    ops: list[SyncOp] = Field(min_length=1, max_length=500)

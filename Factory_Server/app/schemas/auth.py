from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str
    password: str
    device_name: str = ""


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    must_change_password: bool = False


class RefreshIn(BaseModel):
    refresh_token: str


class ChangePasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str
    role: str
    department_id: int | None = None
    workstation: str = ""
    phone: str = ""
    job_title_id: int | None = None


class UserUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    job_title_id: int | None = None
    full_name: str | None = None
    role: str | None = None
    department_id: int | None = None
    workstation: str | None = None
    phone: str | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    department_id: int | None = None
    department: str | None = None
    job_title_id: int | None = None
    job_title: str | None = None
    workstation: str = ""
    xp: int = 0
    level: int = 1
    permissions: list[str] = []


class RolePermsIn(BaseModel):
    permissions: list[str]


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    rank: int = Field(ge=0, le=99)  # 100 is reserved for owner
    permissions: list[str] = []


class AwardIn(BaseModel):
    xp: int = Field(ge=1, le=10000)
    reason: str = Field(min_length=3, max_length=300)


class SelfUpdate(BaseModel):
    username: str | None = Field(default=None, min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=40)


class JobTitleIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    process_ids: list[int] = []


class JobTitlePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None
    process_ids: list[int] | None = None


class AutoAssignIn(BaseModel):
    order_id: int | None = None
    process_id: int | None = None
    task_ids: list[int] | None = None
    dry_run: bool = False


class AutoAssignSetting(BaseModel):
    enabled: bool


class PreferencesIn(BaseModel):
    primary_process_id: int | None = None
    secondary_process_id: int | None = None
    other_process_ids: list[int] = []
    preferred_workstation: str | None = Field(default=None, max_length=100)
    auto_assign_enabled: bool | None = None
    max_active_tasks: int | None = Field(default=None, ge=1, le=50)


class AvailabilityIn(BaseModel):
    availability: str = Field(pattern=r"^(available|working|on_break|on_leave|unavailable)$")


class CancelTaskIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ScheduleIn(BaseModel):
    priority: int | None = Field(default=None, ge=1, le=4)
    delivery_date: str | None = None  # ISO date, or "" / null with clear_date
    clear_date: bool = False

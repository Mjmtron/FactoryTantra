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


class UserUpdate(BaseModel):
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

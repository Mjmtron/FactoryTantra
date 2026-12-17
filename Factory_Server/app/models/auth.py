"""users, roles, permissions, sessions, departments, employees."""
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.db import Base
from app.models.base import TimestampMixin


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True)  # e.g. "inventory.write"
    description: Mapped[str] = mapped_column(String(255), default="")


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)  # owner / admin / employee (exactly three since v2.1)
    rank: Mapped[int] = mapped_column(Integer, default=0)  # higher = more privileged
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions: Mapped[list[Permission]] = relationship(secondary="role_permissions", lazy="selectin")


class Department(Base, TimestampMixin):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str] = mapped_column(String(500), default="", server_default="")     # v4.1


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))   # V4.0
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))      # V4.0: set => listed under Archived Employees
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[Role] = relationship(lazy="joined")
    employee: Mapped["Employee"] = relationship(back_populates="user", uselist=False, lazy="joined")

    @property
    def is_non_floor(self) -> bool:
        """True for accounts that do not take part in production (no tasks / XP / streaks): owner and developer roles, unless the
        owner switched `works_on_floor` on for that person. Admin and employee accounts always take part."""
        from app.core.permissions import NON_FLOOR_ROLES
        return self.role.name in NON_FLOOR_ROLES and not (self.employee is not None and self.employee.works_on_floor)


class Employee(Base, TimestampMixin):
    """Factory-floor profile of a user: department, workstation and gamification state."""
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    job_title_id: Mapped[int | None] = mapped_column(ForeignKey("job_titles.id"))
    workstation: Mapped[str] = mapped_column(String(100), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    xp: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[int] = mapped_column(Integer, default=1)
    streak_days: Mapped[int] = mapped_column(Integer, default=0)
    last_active_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # v2.1 - availability + assignment preferences
    # v4.3: an Owner/Developer account normally stays out of production. The owner can switch this on so that person (who also has a
    # department / job title) can be assigned work, earn XP and appear in the team - one account, no duplicate profile.
    works_on_floor: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    availability: Mapped[str] = mapped_column(String(20), default="available", server_default="available")
    auto_assign_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    max_active_tasks: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    user: Mapped[User] = relationship(back_populates="employee")
    department: Mapped[Department] = relationship(lazy="joined")
    job_title: Mapped["JobTitle"] = relationship(lazy="joined")


class UserSession(Base):
    """One row per login. Revoking (logout / deactivate) invalidates its tokens."""
    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    device_name: Mapped[str] = mapped_column(String(150), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DepartmentProcess(Base):
    """Which departments may work on a process (many-to-many, configurable)."""
    __tablename__ = "department_processes"
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True)


class JobTitle(Base, TimestampMixin):
    """Designation / job title (Designer, Laser Operator ...). Editable at runtime. Linked to the stages its holders
    can perform, which is what automatic job assignment uses."""
    __tablename__ = "job_titles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class JobTitleProcess(Base):
    __tablename__ = "job_title_processes"
    job_title_id: Mapped[int] = mapped_column(ForeignKey("job_titles.id", ondelete="CASCADE"), primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True)


class XpAward(Base):
    """Append-only record of bonus XP ("extra credits") given by an owner/administrator."""
    __tablename__ = "xp_awards"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(300))
    awarded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppSetting(Base):
    """Small key/value settings (e.g. auto_assign_enabled)."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), default="")


AVAILABILITY = ("available", "working", "on_break", "on_leave", "unavailable")
PREFERENCE_LEVELS = ("primary", "secondary", "other")


class EmployeeTaskPreference(Base):
    """DEFAULT TASK PREFERENCES: which manufacturing processes an employee prefers. Preferences only RANK people who are
    already eligible (job title / department); they never grant eligibility. One primary and one secondary at most."""
    __tablename__ = "employee_task_preferences"
    __table_args__ = (
        Index("uq_pref_one_primary", "user_id", unique=True, postgresql_where=text("level = 'primary'")),
        Index("uq_pref_one_secondary", "user_id", unique=True, postgresql_where=text("level = 'secondary'")),
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    process_id: Mapped[int] = mapped_column(ForeignKey("processes.id", ondelete="CASCADE"), primary_key=True)
    level: Mapped[str] = mapped_column(String(10))


class EmployeeJobTitle(Base):
    """v3.0: additional job titles (roles) an employee is authorised for, besides Employee.job_title_id."""
    __tablename__ = "employee_job_titles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    job_title_id: Mapped[int] = mapped_column(ForeignKey("job_titles.id", ondelete="CASCADE"), primary_key=True)


def non_floor_sql():
    """SQL twin of User.is_non_floor (needs `users` and `roles` in the query's FROM)."""
    from sqlalchemy import and_, exists
    from sqlalchemy.orm import aliased
    from app.core.permissions import NON_FLOOR_ROLES
    e = aliased(Employee)
    return and_(Role.name.in_(NON_FLOOR_ROLES), ~exists().where(e.user_id == User.id, e.works_on_floor.is_(True)))

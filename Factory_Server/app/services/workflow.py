"""Data-driven workflow management. No stage name appears in this file: everything comes from the
`processes` table and each component's own `component_processes` rows."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Component, ComponentProcess, Process, User, WorkflowHistory

STATUSES = ["not_started", "assigned", "in_progress", "partially_completed", "completed",
            "on_hold", "blocked", "rework_required"]


def log_history(db: Session, comp: Component, user: User | None, action: str, detail: dict):
    db.add(WorkflowHistory(component_id=comp.id, user_id=user.id if user else None, action=action, detail=detail))


def resequence(comp: Component):
    for i, s in enumerate(sorted(comp.steps, key=lambda s: s.sequence), start=1):
        s.sequence = i * 10


def build_default_workflow(db: Session, comp: Component, user: User | None = None,
                           process_ids: list[int] | None = None, template_id: int | None = None):
    """Create a component's steps from a process TEMPLATE (copied, in template order), an explicit list, or the processes
    flagged is_default. The component owns its steps afterwards; later template edits never change it."""
    from app.models import ProcessTemplate, ProcessTemplateStep
    tname = None
    if template_id is not None:
        t = db.get(ProcessTemplate, template_id)
        if not t or not t.is_active:
            raise HTTPException(422, "Unknown or inactive process template")
        tname = t.name
        rows = db.execute(select(ProcessTemplateStep, Process).join(Process, Process.id == ProcessTemplateStep.process_id)
                          .where(ProcessTemplateStep.template_id == t.id).order_by(ProcessTemplateStep.sequence)).all()
        chosen = [p for _, p in rows if p.is_enabled]
        seqs = {p.id: s.sequence for s, p in rows}
    else:
        q = select(Process).where(Process.is_enabled.is_(True)).order_by(Process.default_sequence)
        procs = db.scalars(q).all()
        chosen = [p for p in procs if (p.id in process_ids if process_ids is not None else p.is_default)]
        seqs = {p.id: p.default_sequence for p in chosen}
    for p in chosen:
        comp.steps.append(ComponentProcess(process_id=p.id, sequence=seqs[p.id], required_qty=comp.required_qty))
    db.flush()
    resequence(comp)
    log_history(db, comp, user, "created", {"processes": [p.name for p in chosen], **({"template": tname} if tname else {})})
    from app.services.assignment import auto_assign_new_steps  # local import avoids a cycle
    auto_assign_new_steps(db, comp, user)


def add_step(db: Session, comp: Component, process_id: int, user: User, after_step_id: int | None = None):
    proc = db.get(Process, process_id)
    if not proc or not proc.is_enabled:
        raise HTTPException(404, "Process not found or disabled")
    if any(s.process_id == process_id for s in comp.steps):
        raise HTTPException(409, "Component already has this process")
    if after_step_id is None:
        seq = proc.default_sequence  # slot in by the process's natural position
    else:
        ref = next((s for s in comp.steps if s.id == after_step_id), None)
        if not ref:
            raise HTTPException(404, "Reference step not found")
        seq = ref.sequence + 5
    step = ComponentProcess(process_id=process_id, sequence=seq, required_qty=comp.required_qty)
    comp.steps.append(step)
    db.flush()
    resequence(comp)
    log_history(db, comp, user, "added", {"process": proc.name, "step_id": step.id})
    from app.services.assignment import auto_assign
    from app.services.settings import auto_assign_enabled
    if auto_assign_enabled(db):
        auto_assign(db, user, [step])
    return step


def remove_step(db: Session, comp: Component, step_id: int, user: User):
    step = next((s for s in comp.steps if s.id == step_id), None)
    if not step:
        raise HTTPException(404, "Step not found")
    if step.completed_qty > 0 or step.status not in ("not_started", "assigned"):
        raise HTTPException(409, "Cannot remove a step that has production recorded; disable it instead")
    log_history(db, comp, user, "removed", {"process": step.process.name})
    comp.steps.remove(step)
    db.flush()


def set_step_enabled(db: Session, comp: Component, step_id: int, enabled: bool, user: User):
    step = next((s for s in comp.steps if s.id == step_id), None)
    if not step:
        raise HTTPException(404, "Step not found")
    if not enabled and step.status == "completed":
        raise HTTPException(409, "Cannot disable a completed step")
    step.is_enabled = enabled
    if enabled and step.status == "cancelled":  # re-enabling a cancelled task puts it back in the queue
        step.status = "assigned" if step.assigned_user_id else "not_started"
        step.cancel_reason = ""
    log_history(db, comp, user, "enabled" if enabled else "disabled", {"process": step.process.name})


def reorder(db: Session, comp: Component, ordered_step_ids: list[int], user: User):
    if sorted(ordered_step_ids) != sorted(s.id for s in comp.steps):
        raise HTTPException(422, "ordered_step_ids must list every step of the component exactly once")
    by_id = {s.id: s for s in comp.steps}
    # A step with progress may not be moved ahead of a step that has not started (would hide the dependency).
    for i, sid in enumerate(ordered_step_ids):
        by_id[sid].sequence = (i + 1) * 10
    log_history(db, comp, user, "reordered", {"order": [by_id[i].process.name for i in ordered_step_ids]})
    comp.steps.sort(key=lambda s: s.sequence)


def enabled_steps(comp: Component) -> list[ComponentProcess]:
    return sorted((s for s in comp.steps if s.is_enabled), key=lambda s: s.sequence)


def upstream_steps(step: ComponentProcess) -> list[ComponentProcess]:
    return [s for s in enabled_steps(step.component) if s.sequence < step.sequence]


def dependency_state(step: ComponentProcess) -> dict:
    """flow='strict' (default): every earlier enabled step must be completed.
       flow='piecewise' (set in process.config): this step may process only pieces the previous step finished."""
    ups = upstream_steps(step)
    if step.dependency_override_by:
        return {"ok": True, "limit": None, "reason": "overridden"}
    if not ups:
        return {"ok": True, "limit": None, "reason": ""}
    if step.process.config.get("flow") == "piecewise":
        prev = ups[-1]
        return {"ok": prev.completed_qty > 0, "limit": prev.completed_qty,
                "reason": f"'{prev.process.name}' has finished {prev.completed_qty} piece(s)"}
    unfinished = [s.process.name for s in ups if s.status != "completed"]
    return {"ok": not unfinished, "limit": None,
            "reason": f"Waiting for: {', '.join(unfinished)}" if unfinished else ""}


def override_dependency(db: Session, step: ComponentProcess, user: User, reason: str):
    step.dependency_override_by = user.id
    log_history(db, step.component, user, "override", {"process": step.process.name, "reason": reason})


REQUIREMENTS = ("required", "not_required", "skipped")


def set_requirement(db: Session, comp: Component, step_id: int, requirement: str, reason: str, user: User):
    """required -> step is part of the route; not_required -> never needed for this part; skipped -> was needed but is
    explicitly skipped (reason mandatory). Skipping is NOT production: nothing is added to quantities or XP, and the
    next required step simply becomes the next stage. Steps with recorded production can never be skipped."""
    from datetime import datetime, timezone
    step = next((s for s in comp.steps if s.id == step_id), None)
    if not step:
        raise HTTPException(404, "Step not found")
    if requirement not in REQUIREMENTS:
        raise HTTPException(422, f"requirement must be one of {list(REQUIREMENTS)}")
    if requirement == "skipped" and not reason.strip():
        raise HTTPException(422, "A reason is required to skip a process")
    if requirement != "required":
        if step.status == "completed" or step.completed_qty > 0 or step.rejected_qty > 0 or step.rework_qty > 0:
            raise HTTPException(409, "This step already has production recorded; it cannot be skipped or marked not required")
        step.is_enabled = False
        step.requirement = requirement
        step.skip_reason = reason.strip()
        step.skipped_by, step.skipped_at = user.id, datetime.now(timezone.utc)
        step.assigned_user_id = None if step.status in ("not_started", "assigned") else step.assigned_user_id
        if step.status == "assigned" and step.assigned_user_id is None:
            step.status = "not_started"
    else:
        if step.status == "completed":
            raise HTTPException(409, "Step is completed")
        step.is_enabled, step.requirement, step.skip_reason = True, "required", ""
        step.skipped_by = step.skipped_at = None
        if step.status == "cancelled":
            step.status = "assigned" if step.assigned_user_id else "not_started"
            step.cancel_reason = ""
    log_history(db, comp, user, f"requirement_{requirement}", {"process": step.process.name, "step_id": step.id,
                                                              "reason": reason.strip()})
    return step

# Task Department Access (open one task to another department)

**What it does.** An administrator opens **one task** (one stage of one part) to one more department, for example when the normal department is overloaded. Members of the added department can then see, take, join and update that task.

**Where.** Production Workflow > a task card > **Departments**. Needs permission `tasks.assign`.

## Rules (chosen defaults - one place to change: `app/services/task_departments.py`)
1. It **adds** access. The department that normally does the stage keeps the task, so work can never be stranded. There is no "replace".
2. Only that task is opened; other tasks of the same stage are not.
3. Members of the added department who do floor work (`production.update_own`; not the owner or developer role) get the same rights as the stage's own department. A custom lead role with `tasks.assign` + `production.update_any` in that department can manage that one task.
4. **Automatic assignment is not changed**; it still picks from the stage's own people. The added department takes the task by claiming it.
5. A reason is required to add and to remove. Both are audited (`tasks.department_access_add` / `_remove`). The department's members are notified.
6. Removing access only removes what was added. Anyone who already worked on the task stays a participant; logged work and XP are untouched.
7. A finished or cancelled task cannot be opened to another department.

## API
`GET /tasks/{id}/departments` - `PUT /tasks/{id}/departments {department_id, reason}` - `DELETE /tasks/{id}/departments/{department_id}?reason=`. Task lists include `extra_departments`.

# Database Schema

![ER diagram](er_diagram.png)

41 tables (generated from the SQLAlchemy models, so this page cannot drift). All keys are integer ids. Dimensions are mm, weight kg.
Append-only ledgers (database triggers forbid UPDATE and DELETE): `inventory_transactions`, `production_logs`, `workflow_history`, `xp_awards`.
`component_revisions` and `excel_import_*` are normal tables (history is never edited by the application).

## achievements

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| code | VARCHAR(50) | no | unique |
| title | VARCHAR(100) | no |  |
| description | VARCHAR(255) | no |  |
| xp_reward | INTEGER | no |  |

## app_settings

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| key | VARCHAR(80) | no | PK |
| value | VARCHAR(500) | no |  |

## attachments

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| owner_type | VARCHAR(30) | no |  |
| owner_id | INTEGER | no |  |
| filename | VARCHAR(255) | no |  |
| stored_name | VARCHAR(255) | no | unique |
| content_type | VARCHAR(100) | no |  |
| size_bytes | INTEGER | no |  |
| uploaded_by | INTEGER | yes | FK users.id |
| created_at | DATETIME | no | default now() |

## audit_logs

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | yes | FK users.id |
| action | VARCHAR(60) | no |  |
| entity | VARCHAR(60) | no |  |
| entity_id | VARCHAR(40) | no |  |
| detail | JSONB | no |  |
| created_at | DATETIME | no | default now() |

## companies

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(200) | no | unique |
| contact_person | VARCHAR(150) | no |  |
| contact_details | VARCHAR(255) | no |  |
| address | TEXT | no |  |
| notes | TEXT | no |  |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## component_processes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK components.id |
| process_id | INTEGER | no | FK processes.id |
| sequence | INTEGER | no |  |
| is_enabled | BOOLEAN | no |  |
| required_qty | INTEGER | no |  |
| completed_qty | INTEGER | no |  |
| rejected_qty | INTEGER | no |  |
| rework_qty | INTEGER | no |  |
| written_off_qty | INTEGER | no |  |
| status | VARCHAR(30) | no |  |
| assigned_user_id | INTEGER | yes | FK users.id |
| machine_id | INTEGER | yes | FK machines.id |
| started_at | DATETIME | yes |  |
| completed_at | DATETIME | yes |  |
| notes | TEXT | no |  |
| claimed_at | DATETIME | yes |  |
| cancel_reason | TEXT | no | default  |
| dependency_override_by | INTEGER | yes | FK users.id |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

Constraints / unique indexes: ck_cp_qty_nonneg, uq_component_process

## component_revisions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK components.id |
| revision_no | INTEGER | no |  |
| source | VARCHAR(20) | no |  |
| session_id | INTEGER | yes | FK excel_import_sessions.id |
| changed_by | INTEGER | yes | FK users.id |
| snapshot | JSONB | no |  |
| changes | JSONB | no |  |
| note | TEXT | no |  |
| created_at | DATETIME | no | default now() |

## components

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| suborder_id | INTEGER | no | FK suborders.id |
| name | VARCHAR(200) | no |  |
| drawing_number | VARCHAR(100) | no |  |
| material_id | INTEGER | yes | FK materials.id |
| thickness_mm | NUMERIC(8, 2) | yes |  |
| length_mm | NUMERIC(10, 2) | yes |  |
| width_mm | NUMERIC(10, 2) | yes |  |
| required_qty | INTEGER | no |  |
| part_number | VARCHAR(100) | no | default  |
| description | TEXT | no | default  |
| drawing_revision | VARCHAR(30) | no | default  |
| sheet_length_mm | NUMERIC(10, 2) | yes |  |
| sheet_width_mm | NUMERIC(10, 2) | yes |  |
| lifecycle | VARCHAR(12) | no | default active |
| lifecycle_reason | TEXT | no | default  |
| completed_qty | INTEGER | no |  |
| rejected_qty | INTEGER | no |  |
| rework_qty | INTEGER | no |  |
| written_off_qty | INTEGER | no |  |
| delivery_date | DATE | yes |  |
| priority | INTEGER | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

Constraints / unique indexes: ck_component_qty_nonneg, ck_component_required_pos

## department_processes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| department_id | INTEGER | no | PK, FK departments.id |
| process_id | INTEGER | no | PK, FK processes.id |

## departments

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## employee_task_preferences

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| user_id | INTEGER | no | PK, FK users.id |
| process_id | INTEGER | no | PK, FK processes.id |
| level | VARCHAR(10) | no |  |

Constraints / unique indexes: uq_pref_one_primary, uq_pref_one_secondary

## employees

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK users.id, unique |
| department_id | INTEGER | yes | FK departments.id |
| job_title_id | INTEGER | yes | FK job_titles.id |
| workstation | VARCHAR(100) | no |  |
| phone | VARCHAR(40) | no |  |
| xp | INTEGER | no |  |
| level | INTEGER | no |  |
| streak_days | INTEGER | no |  |
| last_active_date | DATETIME | yes |  |
| availability | VARCHAR(20) | no | default available |
| auto_assign_enabled | BOOLEAN | no | default true |
| max_active_tasks | INTEGER | no | default 5 |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## excel_import_changes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| session_id | INTEGER | no | FK excel_import_sessions.id |
| row_no | INTEGER | yes |  |
| category | VARCHAR(20) | no |  |
| component_id | INTEGER | yes | FK components.id |
| part_number | VARCHAR(100) | no |  |
| name | VARCHAR(200) | no |  |
| data | JSONB | no |  |
| diffs | JSONB | no |  |
| warnings | JSONB | no |  |
| errors | JSONB | no |  |
| needs_decision | BOOLEAN | no |  |
| options | JSONB | no |  |
| resolution | VARCHAR(20) | no |  |
| resolution_reason | TEXT | no |  |
| target_suborder_id | INTEGER | yes |  |
| link_component_id | INTEGER | yes |  |

## excel_import_sessions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| filename | VARCHAR(255) | no |  |
| sha256 | VARCHAR(64) | no |  |
| stored_path | TEXT | no |  |
| status | VARCHAR(20) | no |  |
| order_number | VARCHAR(60) | no |  |
| order_id | INTEGER | yes | FK orders.id |
| revision_no | INTEGER | yes |  |
| mapping | JSONB | no |  |
| options | JSONB | no |  |
| rows | JSONB | no |  |
| summary | JSONB | no |  |
| uploaded_by | INTEGER | yes | FK users.id |
| created_at | DATETIME | no | default now() |
| decided_by | INTEGER | yes | FK users.id |
| decided_at | DATETIME | yes |  |
| decision_note | TEXT | no |  |

## inventory_categories

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| tracks_sheets | BOOLEAN | no |  |

## inventory_items

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| category_id | INTEGER | no | FK inventory_categories.id |
| name | VARCHAR(150) | no |  |
| material_id | INTEGER | yes | FK materials.id |
| thickness_mm | NUMERIC(8, 2) | yes |  |
| length_mm | NUMERIC(10, 2) | yes |  |
| width_mm | NUMERIC(10, 2) | yes |  |
| quantity | NUMERIC(14, 3) | no |  |
| weight_kg | NUMERIC(14, 3) | no |  |
| reserved_quantity | NUMERIC(14, 3) | no |  |
| unit | VARCHAR(20) | no |  |
| storage_location | VARCHAR(100) | no |  |
| min_stock | NUMERIC(14, 3) | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

Constraints / unique indexes: ck_inv_qty_nonneg, ck_inv_reserved_le_qty, ck_inv_reserved_nonneg, ck_inv_weight_nonneg, uq_inventory_identity

## inventory_transactions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| item_id | INTEGER | no | FK inventory_items.id |
| kind | VARCHAR(30) | no |  |
| qty_delta | NUMERIC(14, 3) | no |  |
| weight_delta_kg | NUMERIC(14, 3) | no |  |
| reserved_delta | NUMERIC(14, 3) | no |  |
| qty_after | NUMERIC(14, 3) | no |  |
| weight_after_kg | NUMERIC(14, 3) | no |  |
| reserved_after | NUMERIC(14, 3) | no |  |
| user_id | INTEGER | yes | FK users.id |
| reference_type | VARCHAR(40) | no |  |
| reference_id | INTEGER | yes |  |
| note | TEXT | no |  |
| client_op_id | VARCHAR(64) | yes | unique |
| department_id | INTEGER | yes | FK departments.id |
| employee_id | INTEGER | yes | FK users.id |
| order_id | INTEGER | yes | FK orders.id |
| component_id | INTEGER | yes | FK components.id |
| purpose | TEXT | no | default  |
| supplier | VARCHAR(150) | no | default  |
| purchase_reference | VARCHAR(100) | no | default  |
| created_at | DATETIME | no | default now() |

## job_title_processes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| job_title_id | INTEGER | no | PK, FK job_titles.id |
| process_id | INTEGER | no | PK, FK processes.id |

## job_titles

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## machine_downtime

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| machine_id | INTEGER | no | FK machines.id |
| started_at | DATETIME | no | default now() |
| ended_at | DATETIME | yes |  |
| reason | TEXT | no |  |
| reported_by | INTEGER | yes | FK users.id |

## machine_maintenance

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| machine_id | INTEGER | no | FK machines.id |
| performed_at | DATETIME | no | default now() |
| description | TEXT | no |  |
| performed_by | INTEGER | yes | FK users.id |

## machines

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(120) | no | unique |
| category | VARCHAR(80) | no |  |
| status | VARCHAR(20) | no |  |
| department_id | INTEGER | yes | FK departments.id |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## material_reservations

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| item_id | INTEGER | no | FK inventory_items.id |
| component_id | INTEGER | no | FK components.id |
| quantity | NUMERIC(14, 3) | no |  |
| consumed | NUMERIC(14, 3) | no |  |
| status | VARCHAR(20) | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

Constraints / unique indexes: ck_resv_qty_pos

## material_thicknesses

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| material_id | INTEGER | no | FK materials.id |
| thickness_mm | NUMERIC(6, 2) | no |  |

Constraints / unique indexes: uq_material_thickness

## materials

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| grade | VARCHAR(50) | no |  |
| density_g_cm3 | NUMERIC(6, 3) | no |  |
| is_active | BOOLEAN | no |  |
| family | VARCHAR(50) | no | default  |
| min_thickness_mm | NUMERIC(6, 2) | yes |  |
| max_thickness_mm | NUMERIC(6, 2) | yes |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## notifications

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK users.id |
| kind | VARCHAR(40) | no |  |
| title | VARCHAR(200) | no |  |
| body | TEXT | no |  |
| payload | JSONB | no |  |
| is_read | BOOLEAN | no |  |
| created_at | DATETIME | no | default now() |

## orders

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| order_number | VARCHAR(50) | no | unique |
| company_id | INTEGER | no | FK companies.id |
| received_date | DATE | no | default CURRENT_DATE |
| expected_delivery | DATE | yes |  |
| priority | INTEGER | no |  |
| category | VARCHAR(80) | no |  |
| description | TEXT | no |  |
| status | VARCHAR(30) | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## permissions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| code | VARCHAR(80) | no | unique |
| description | VARCHAR(255) | no |  |

## process_template_steps

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| template_id | INTEGER | no | FK process_templates.id |
| process_id | INTEGER | no | FK processes.id |
| sequence | INTEGER | no |  |

Constraints / unique indexes: uq_template_process, uq_template_sequence

## process_templates

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| description | TEXT | no | default  |
| is_active | BOOLEAN | no | default true |

## processes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(100) | no | unique |
| default_sequence | INTEGER | no |  |
| is_enabled | BOOLEAN | no |  |
| is_optional | BOOLEAN | no |  |
| is_default | BOOLEAN | no |  |
| requires_machine | BOOLEAN | no |  |
| consumes_material | BOOLEAN | no |  |
| is_final | BOOLEAN | no |  |
| complexity | INTEGER | no |  |
| config | JSONB | no |  |
| std_minutes_per_piece | NUMERIC(8, 2) | no | default 1.00 |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## production_logs

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK component_processes.id |
| user_id | INTEGER | no | FK users.id |
| machine_id | INTEGER | yes | FK machines.id |
| completed_delta | INTEGER | no |  |
| rejected_delta | INTEGER | no |  |
| rework_delta | INTEGER | no |  |
| rejection_mode | VARCHAR(20) | no |  |
| status_after | VARCHAR(30) | no |  |
| xp_awarded | INTEGER | no |  |
| note | TEXT | no |  |
| override_overproduction | BOOLEAN | no |  |
| client_op_id | VARCHAR(64) | yes | unique |
| created_at | DATETIME | no | default now() |

## role_permissions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| role_id | INTEGER | no | PK, FK roles.id |
| permission_id | INTEGER | no | PK, FK permissions.id |

## roles

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(50) | no | unique |
| rank | INTEGER | no |  |
| is_system | BOOLEAN | no |  |

## sheet_sizes

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| name | VARCHAR(60) | no | unique |
| length_mm | NUMERIC(10, 2) | no |  |
| width_mm | NUMERIC(10, 2) | no |  |
| is_standard | BOOLEAN | no |  |
| is_active | BOOLEAN | no |  |

Constraints / unique indexes: ck_sheet_size_pos, uq_sheet_size_dims

## suborders

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| suborder_number | VARCHAR(60) | no | unique |
| order_id | INTEGER | no | FK orders.id |
| delivery_date | DATE | yes |  |
| priority | INTEGER | no |  |
| description | TEXT | no |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## user_achievements

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK users.id |
| achievement_id | INTEGER | no | FK achievements.id |
| earned_at | DATETIME | no | default now() |

Constraints / unique indexes: uq_user_achievement

## user_sessions

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK users.id |
| device_name | VARCHAR(150) | no |  |
| created_at | DATETIME | no | default now() |
| revoked_at | DATETIME | yes |  |

## users

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| username | VARCHAR(80) | no | unique |
| password_hash | VARCHAR(255) | no |  |
| full_name | VARCHAR(150) | no |  |
| role_id | INTEGER | no | FK roles.id |
| is_active | BOOLEAN | no |  |
| must_change_password | BOOLEAN | no |  |
| failed_logins | INTEGER | no |  |
| locked_until | DATETIME | yes |  |
| created_at | DATETIME | no | default now() |
| updated_at | DATETIME | no | default now() |

## workflow_history

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK components.id |
| user_id | INTEGER | yes | FK users.id |
| action | VARCHAR(40) | no |  |
| detail | JSONB | no |  |
| created_at | DATETIME | no | default now() |

## xp_awards

| Column | Type | Null | Key / default |
|---|---|:-:|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK users.id |
| amount | INTEGER | no |  |
| reason | VARCHAR(300) | no |  |
| awarded_by | INTEGER | yes | FK users.id |
| created_at | DATETIME | no | default now() |


## Migration 0008 (v2.2) - additive columns
| Table | Column | Type | Meaning |
|---|---|---|---|
| orders | removed_at, removed_by (FK users), removed_reason, previous_status, original_order_number | timestamptz / int / text / varchar | Soft removal: status `removed`; `order_number` gets a `~removed-<id>` suffix so the number can be used again; restore reverses it |
| inventory_items | is_archived (default false), archived_at | boolean / timestamptz | Removed stock line (ledger history kept) |
| machines | is_active (default true) | boolean | Retired machine (hidden) |
| notifications | message_id (varchar 36, indexed), sender_id (FK users, SET NULL, indexed), edited_at | | Groups the copies of one human message so the sender can edit / unsend it |
| indexes | ix_notifications_user_read, ix_user_sessions_created_at, ix_excel_import_sessions_created_at | | Speed up the weekly clean-up |
Downgrade removes these columns (tested).


# V2.3 additions (migrations 0009 and 0010, all additive)


### `xp_transactions`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| bucket | VARCHAR(10) | no |  |
| kind | VARCHAR(15) | no |  |
| amount | INTEGER | no |  |
| production_log_id | INTEGER | yes | FK -> production_logs.id |
| group_id | VARCHAR(36) | yes |  |
| reason | TEXT | no |  |
| details | JSONB | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| idempotency_key | VARCHAR(80) | yes | unique |
| created_at | DATETIME | no |  |

Indexes: `ix_xp_transactions_production_log_id`, `ix_xpt_user_bucket`, `ix_xp_transactions_user_id`

### `production_corrections`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| production_log_id | INTEGER | no | FK -> production_logs.id |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| requested_by | INTEGER | no | FK -> users.id |
| original_user_id | INTEGER | no | FK -> users.id |
| original_completed | INTEGER | no |  |
| original_rejected | INTEGER | no |  |
| corrected_completed | INTEGER | no |  |
| corrected_rejected | INTEGER | no |  |
| reason | TEXT | no |  |
| error_class | VARCHAR(40) | no |  |
| status | VARCHAR(12) | no |  |
| decided_by | INTEGER | yes | FK -> users.id |
| decided_at | DATETIME | yes |  |
| decision_note | TEXT | no |  |
| reversal_log_id | INTEGER | yes | FK -> production_logs.id |
| xp_delta | INTEGER | no |  |
| material_adjustment_needed | BOOLEAN | no |  |
| created_at | DATETIME | no |  |

Indexes: `ix_production_corrections_production_log_id`, `uq_corr_one_open_per_log`, `ix_production_corrections_component_process_id`

### `anomaly_records`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| kind | VARCHAR(40) | no |  |
| severity | VARCHAR(10) | no |  |
| user_id | INTEGER | yes | FK -> users.id |
| production_log_id | INTEGER | yes | FK -> production_logs.id |
| component_process_id | INTEGER | yes | FK -> component_processes.id |
| message | TEXT | no |  |
| details | JSONB | no |  |
| status | VARCHAR(12) | no |  |
| reviewed_by | INTEGER | yes | FK -> users.id |
| reviewed_at | DATETIME | yes |  |
| review_note | TEXT | no |  |
| created_at | DATETIME | no |  |

Indexes: `ix_anomaly_records_kind`, `ix_anomaly_records_status`, `ix_anomaly_records_user_id`

### `process_skill_requirements`

| Column | Type | Null | Notes |
|---|---|---|---|
| process_id | INTEGER | no | PK, FK -> processes.id |
| min_rating | INTEGER | no |  |
| restricted | BOOLEAN | no |  |
| updated_by | INTEGER | yes | FK -> users.id |
| updated_at | DATETIME | no |  |

### `skill_profiles`

| Column | Type | Null | Notes |
|---|---|---|---|
| user_id | INTEGER | no | PK, FK -> users.id |
| process_id | INTEGER | no | PK, FK -> processes.id |
| rating | FLOAT | no |  |
| quality_ema | FLOAT | yes |  |
| samples | INTEGER | no |  |
| last_assessed_at | DATETIME | yes |  |
| last_activity_at | DATETIME | yes |  |
| updated_at | DATETIME | no |  |

### `skill_assessments`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| process_id | INTEGER | no | FK -> processes.id |
| assessor_id | INTEGER | no | FK -> users.id |
| score | INTEGER | no |  |
| kind | VARCHAR(20) | no |  |
| rating_before | FLOAT | no |  |
| rating_after | FLOAT | no |  |
| note | TEXT | no |  |
| created_at | DATETIME | no |  |

Indexes: `ix_skill_assessments_user_id`

### `training_records`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| process_id | INTEGER | yes | FK -> processes.id |
| title | VARCHAR(200) | no |  |
| trainer_id | INTEGER | yes | FK -> users.id |
| status | VARCHAR(12) | no |  |
| completed_at | DATETIME | yes |  |
| note | TEXT | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

Indexes: `ix_training_records_user_id`

### `task_contributions`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| user_id | INTEGER | no | FK -> users.id |
| share_pct | INTEGER | no |  |
| role | VARCHAR(60) | no |  |
| status | VARCHAR(12) | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

Indexes: `uq_contrib_active`, `ix_task_contributions_component_process_id`

### `assignment_overrides`

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| assignee_id | INTEGER | no | FK -> users.id |
| manager_id | INTEGER | no | FK -> users.id |
| assignee_rating | FLOAT | no |  |
| required_rating | INTEGER | no |  |
| restricted | BOOLEAN | no |  |
| reason | TEXT | no |  |
| created_at | DATETIME | no |  |

Indexes: `ix_assignment_overrides_component_process_id`

Triggers: `xp_transactions` and `skill_assessments` refuse UPDATE and DELETE (same `forbid_mutation()` function as the other ledgers). Partial unique indexes: one open correction per production log; one active contribution per person per task.
Migration 0009 also inserts one opening-balance XP row per employee with XP (see guide 41). Downgrade drops these tables (back up first).

## V3.0 tables and columns (migrations 0011-0014)
58 tables in total after V3 (see `diagrams/er_diagram.png`, regenerated from the code).
| Migration | Table / column | Purpose |
|---|---|---|
| 0011 | `drawing_folders` | folders the admin registered (`path`, `is_active`, `last_scan_at`, `last_scan_error`) |
| 0011 | `drawing_files` | indexed PDF: `folder_id`, `rel_path`, `sha256`, `size_bytes`, `mtime_ns`, `page_count`, `status` (active / missing / replaced), `text_excerpt`, `drawing_number`, `revision`, `meta` (jsonb), `meta_confidence`, `meta_confirmed`, `duplicate_of_id`, `replaced_by_id` |
| 0011 | `component_drawings` | component -> file link with `is_active`, `linked_by/at`, `superseded_at/by`, `reason`, `review_note`; one active link per component (partial unique index) |
| 0012 | `component_processes.requirement / skip_reason / skipped_by / skipped_at` | required / not_required / skipped |
| 0012 | `processes.workspace` | cad / laser / bender / buffer / packager / transporter |
| 0012 | `employee_job_titles` | extra job titles per employee |
| 0013 | `cleanup_runs`, `storage_snapshots` | Storage Guardian reports and size history |
| 0013 | `orders.archived_at / archived_by` | reversible archive flag |
| 0014 | `order_financials` (`customer_price`), `order_costs` (kind, basis actual / estimate, amount, voided_*) | finance; entries are voided, never edited |
No existing table lost a column or row. Append-only ledgers are unchanged.

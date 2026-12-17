# Database Reference

> Generated from the V4.1.0 source code by `tools/gen_reference.py`. Do not edit by hand: change the code and regenerate.

68 tables (PostgreSQL). Schema is managed only by Alembic migrations (`migrations/versions`). History tables (inventory, production, workflow, XP, inspections) are append-only: database triggers reject UPDATE/DELETE.

## achievements

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| code | VARCHAR | no | unique |
| title | VARCHAR | no |  |
| description | VARCHAR | no |  |
| xp_reward | INTEGER | no |  |

## app_settings

| Column | Type | Null | Notes |
|---|---|---|---|
| key | VARCHAR | no | PK |
| value | VARCHAR | no |  |

## companies

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| contact_person | VARCHAR | no |  |
| contact_details | VARCHAR | no |  |
| address | TEXT | no |  |
| notes | TEXT | no |  |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## departments

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| is_active | BOOLEAN | no |  |
| description | VARCHAR | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## error_events

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| created_at | DATETIME | no |  |
| category | VARCHAR | no |  |
| request_id | VARCHAR | no |  |
| method | VARCHAR | no |  |
| path | VARCHAR | no |  |
| status_code | INTEGER | yes |  |
| exc_type | VARCHAR | no |  |
| message | TEXT | no |  |
| traceback | TEXT | no |  |
| user_id | INTEGER | yes |  |

## inventory_categories

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| tracks_sheets | BOOLEAN | no |  |

## job_titles

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## materials

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| grade | VARCHAR | no |  |
| density_g_cm3 | NUMERIC | no |  |
| is_active | BOOLEAN | no |  |
| family | VARCHAR | no |  |
| min_thickness_mm | NUMERIC | yes |  |
| max_thickness_mm | NUMERIC | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## permissions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| code | VARCHAR | no | unique |
| description | VARCHAR | no |  |

## process_templates

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| description | TEXT | no |  |
| is_active | BOOLEAN | no |  |

## processes

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| default_sequence | INTEGER | no |  |
| is_enabled | BOOLEAN | no |  |
| is_optional | BOOLEAN | no |  |
| is_default | BOOLEAN | no |  |
| requires_machine | BOOLEAN | no |  |
| consumes_material | BOOLEAN | no |  |
| is_final | BOOLEAN | no |  |
| complexity | INTEGER | no |  |
| config | JSONB | no |  |
| workspace | VARCHAR | no |  |
| std_minutes_per_piece | NUMERIC | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## roles

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| rank | INTEGER | no |  |
| is_system | BOOLEAN | no |  |

## sheet_sizes

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| length_mm | NUMERIC | no |  |
| width_mm | NUMERIC | no |  |
| is_standard | BOOLEAN | no |  |
| is_active | BOOLEAN | no |  |

## storage_snapshots

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| taken_at | DATETIME | no |  |
| total_bytes | BIGINT | no |  |
| detail | JSONB | no |  |

## department_processes

| Column | Type | Null | Notes |
|---|---|---|---|
| department_id | INTEGER | no | PK; FK -> departments.id |
| process_id | INTEGER | no | PK; FK -> processes.id |

## job_title_processes

| Column | Type | Null | Notes |
|---|---|---|---|
| job_title_id | INTEGER | no | PK; FK -> job_titles.id |
| process_id | INTEGER | no | PK; FK -> processes.id |

## machines

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| name | VARCHAR | no | unique |
| category | VARCHAR | no |  |
| status | VARCHAR | no |  |
| department_id | INTEGER | yes | FK -> departments.id |
| is_active | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## material_thicknesses

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| material_id | INTEGER | no | FK -> materials.id |
| thickness_mm | NUMERIC | no |  |

## process_template_steps

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| template_id | INTEGER | no | FK -> process_templates.id |
| process_id | INTEGER | no | FK -> processes.id |
| sequence | INTEGER | no |  |

## role_permissions

| Column | Type | Null | Notes |
|---|---|---|---|
| role_id | INTEGER | no | PK; FK -> roles.id |
| permission_id | INTEGER | no | PK; FK -> permissions.id |

## users

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| username | VARCHAR | no | unique |
| password_hash | VARCHAR | no |  |
| full_name | VARCHAR | no |  |
| role_id | INTEGER | no | FK -> roles.id |
| is_active | BOOLEAN | no |  |
| must_change_password | BOOLEAN | no |  |
| deactivated_at | DATETIME | yes |  |
| archived_at | DATETIME | yes |  |
| failed_logins | INTEGER | no |  |
| locked_until | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## attachments

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| owner_type | VARCHAR | no |  |
| owner_id | INTEGER | no |  |
| filename | VARCHAR | no |  |
| stored_name | VARCHAR | no | unique |
| content_type | VARCHAR | no |  |
| size_bytes | INTEGER | no |  |
| uploaded_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

## audit_logs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | yes | FK -> users.id |
| action | VARCHAR | no |  |
| entity | VARCHAR | no |  |
| entity_id | VARCHAR | no |  |
| detail | JSONB | no |  |
| created_at | DATETIME | no |  |

## cleanup_runs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| started_at | DATETIME | no |  |
| dry_run | BOOLEAN | no |  |
| triggered_by | INTEGER | yes | FK -> users.id |
| report | JSONB | no |  |
| warnings | JSONB | no |  |
| bytes_freed | BIGINT | no |  |

## drawing_aliases

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| kind | VARCHAR | no |  |
| alias | VARCHAR | no |  |
| alias_key | VARCHAR | no |  |
| canonical | VARCHAR | no |  |
| canonical_key | VARCHAR | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

## employee_job_titles

| Column | Type | Null | Notes |
|---|---|---|---|
| user_id | INTEGER | no | PK; FK -> users.id |
| job_title_id | INTEGER | no | PK; FK -> job_titles.id |

## employee_task_preferences

| Column | Type | Null | Notes |
|---|---|---|---|
| user_id | INTEGER | no | PK; FK -> users.id |
| process_id | INTEGER | no | PK; FK -> processes.id |
| level | VARCHAR | no |  |

## employees

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id; unique |
| department_id | INTEGER | yes | FK -> departments.id |
| job_title_id | INTEGER | yes | FK -> job_titles.id |
| workstation | VARCHAR | no |  |
| phone | VARCHAR | no |  |
| xp | INTEGER | no |  |
| level | INTEGER | no |  |
| streak_days | INTEGER | no |  |
| last_active_date | DATETIME | yes |  |
| availability | VARCHAR | no |  |
| auto_assign_enabled | BOOLEAN | no |  |
| max_active_tasks | INTEGER | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## inventory_items

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| category_id | INTEGER | no | FK -> inventory_categories.id |
| name | VARCHAR | no |  |
| material_id | INTEGER | yes | FK -> materials.id |
| thickness_mm | NUMERIC | yes |  |
| length_mm | NUMERIC | yes |  |
| width_mm | NUMERIC | yes |  |
| quantity | NUMERIC | no |  |
| weight_kg | NUMERIC | no |  |
| reserved_quantity | NUMERIC | no |  |
| unit | VARCHAR | no |  |
| storage_location | VARCHAR | no |  |
| min_stock | NUMERIC | no |  |
| is_archived | BOOLEAN | no |  |
| archived_at | DATETIME | yes |  |
| unit_price | NUMERIC | yes |  |
| unit_price_updated_at | DATETIME | yes |  |
| unit_price_updated_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## machine_downtime

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| machine_id | INTEGER | no | FK -> machines.id |
| started_at | DATETIME | no |  |
| ended_at | DATETIME | yes |  |
| reason | TEXT | no |  |
| reported_by | INTEGER | yes | FK -> users.id |

## machine_maintenance

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| machine_id | INTEGER | no | FK -> machines.id |
| performed_at | DATETIME | no |  |
| description | TEXT | no |  |
| performed_by | INTEGER | yes | FK -> users.id |

## notifications

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| kind | VARCHAR | no |  |
| title | VARCHAR | no |  |
| body | TEXT | no |  |
| payload | JSONB | no |  |
| is_read | BOOLEAN | no |  |
| created_at | DATETIME | no |  |
| message_id | VARCHAR | yes |  |
| sender_id | INTEGER | yes | FK -> users.id |
| edited_at | DATETIME | yes |  |
| group_key | VARCHAR | yes |  |
| group_count | INTEGER | no |  |
| updated_at | DATETIME | yes |  |
| event_key | VARCHAR | yes |  |

## orders

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_number | VARCHAR | no | unique |
| company_id | INTEGER | no | FK -> companies.id |
| received_date | DATE | no |  |
| expected_delivery | DATE | yes |  |
| priority | INTEGER | no |  |
| category | VARCHAR | no |  |
| description | TEXT | no |  |
| status | VARCHAR | no |  |
| removed_at | DATETIME | yes |  |
| removed_by | INTEGER | yes | FK -> users.id |
| removed_reason | TEXT | no |  |
| archived_at | DATETIME | yes |  |
| archived_by | INTEGER | yes | FK -> users.id |
| previous_status | VARCHAR | yes |  |
| original_order_number | VARCHAR | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## process_skill_requirements

| Column | Type | Null | Notes |
|---|---|---|---|
| process_id | INTEGER | no | PK; FK -> processes.id |
| min_rating | INTEGER | no |  |
| restricted | BOOLEAN | no |  |
| updated_by | INTEGER | yes | FK -> users.id |
| updated_at | DATETIME | no |  |

## skill_assessments

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| process_id | INTEGER | no | FK -> processes.id |
| assessor_id | INTEGER | no | FK -> users.id |
| score | INTEGER | no |  |
| kind | VARCHAR | no |  |
| rating_before | FLOAT | no |  |
| rating_after | FLOAT | no |  |
| note | TEXT | no |  |
| created_at | DATETIME | no |  |

## skill_profiles

| Column | Type | Null | Notes |
|---|---|---|---|
| user_id | INTEGER | no | PK; FK -> users.id |
| process_id | INTEGER | no | PK; FK -> processes.id |
| rating | FLOAT | no |  |
| quality_ema | FLOAT | yes |  |
| samples | INTEGER | no |  |
| last_assessed_at | DATETIME | yes |  |
| last_activity_at | DATETIME | yes |  |
| updated_at | DATETIME | no |  |

## training_records

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| process_id | INTEGER | yes | FK -> processes.id |
| title | VARCHAR | no |  |
| trainer_id | INTEGER | yes | FK -> users.id |
| status | VARCHAR | no |  |
| completed_at | DATETIME | yes |  |
| note | TEXT | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

## user_achievements

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| achievement_id | INTEGER | no | FK -> achievements.id |
| earned_at | DATETIME | no |  |

## user_sessions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| device_name | VARCHAR | no |  |
| created_at | DATETIME | no |  |
| revoked_at | DATETIME | yes |  |

## xp_awards

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| amount | INTEGER | no |  |
| reason | VARCHAR | no |  |
| awarded_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

## drawing_folders

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| path | VARCHAR | no | unique |
| is_active | BOOLEAN | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |
| last_scan_at | DATETIME | yes |  |
| last_scan_error | TEXT | no |  |
| label | VARCHAR | no |  |
| order_id | INTEGER | yes | FK -> orders.id |
| path_key | VARCHAR | no |  |
| last_verified_at | DATETIME | yes |  |
| verify_state | VARCHAR | no |  |

## excel_import_sessions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| filename | VARCHAR | no |  |
| sha256 | VARCHAR | no |  |
| stored_path | TEXT | no |  |
| status | VARCHAR | no |  |
| order_number | VARCHAR | no |  |
| order_id | INTEGER | yes | FK -> orders.id |
| revision_no | INTEGER | yes |  |
| mapping | JSONB | no |  |
| options | JSONB | no |  |
| rows | JSONB | no |  |
| summary | JSONB | no |  |
| uploaded_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |
| decided_by | INTEGER | yes | FK -> users.id |
| decided_at | DATETIME | yes |  |
| decision_note | TEXT | no |  |

## order_costs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_id | INTEGER | no | FK -> orders.id |
| kind | VARCHAR | no |  |
| basis | VARCHAR | no |  |
| amount | NUMERIC | no |  |
| incurred_on | DATE | no |  |
| note | VARCHAR | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |
| voided_at | DATETIME | yes |  |
| voided_by | INTEGER | yes | FK -> users.id |
| void_reason | VARCHAR | no |  |

## order_financials

| Column | Type | Null | Notes |
|---|---|---|---|
| order_id | INTEGER | no | PK; FK -> orders.id |
| customer_price | NUMERIC | yes |  |
| price_note | VARCHAR | no |  |
| updated_by | INTEGER | yes | FK -> users.id |
| updated_at | DATETIME | no |  |

## order_xp_awards

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_id | INTEGER | no | FK -> orders.id |
| process_id | INTEGER | no | FK -> processes.id |
| user_id | INTEGER | no | FK -> users.id |
| share_pct | NUMERIC | no |  |
| pieces | INTEGER | no |  |
| parts | INTEGER | no |  |
| xp | INTEGER | no |  |
| details | JSONB | no |  |
| created_at | DATETIME | no |  |

## suborders

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| suborder_number | VARCHAR | no | unique |
| order_id | INTEGER | no | FK -> orders.id |
| delivery_date | DATE | yes |  |
| priority | INTEGER | no |  |
| description | TEXT | no |  |
| original_suborder_number | VARCHAR | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## xp_deferred

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| order_id | INTEGER | no | FK -> orders.id |
| process_id | INTEGER | no | FK -> processes.id |
| amount | INTEGER | no |  |
| released_amount | INTEGER | no |  |
| created_at | DATETIME | no |  |
| last_released_at | DATETIME | yes |  |

## components

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| suborder_id | INTEGER | no | FK -> suborders.id |
| name | VARCHAR | no |  |
| drawing_number | VARCHAR | no |  |
| pdf_name | VARCHAR | no |  |
| material_id | INTEGER | yes | FK -> materials.id |
| thickness_mm | NUMERIC | yes |  |
| length_mm | NUMERIC | yes |  |
| width_mm | NUMERIC | yes |  |
| required_qty | INTEGER | no |  |
| part_number | VARCHAR | no |  |
| description | TEXT | no |  |
| drawing_revision | VARCHAR | no |  |
| sheet_length_mm | NUMERIC | yes |  |
| sheet_width_mm | NUMERIC | yes |  |
| lifecycle | VARCHAR | no |  |
| lifecycle_reason | TEXT | no |  |
| completed_qty | INTEGER | no |  |
| rejected_qty | INTEGER | no |  |
| rework_qty | INTEGER | no |  |
| written_off_qty | INTEGER | no |  |
| delivery_date | DATE | yes |  |
| priority | INTEGER | no |  |
| bending_required | BOOLEAN | no |  |
| bending_source | VARCHAR | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## drawing_files

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| folder_id | INTEGER | no | FK -> drawing_folders.id |
| rel_path | VARCHAR | no |  |
| filename | VARCHAR | no |  |
| sha256 | VARCHAR | no |  |
| size_bytes | BIGINT | no |  |
| mtime_ns | BIGINT | no |  |
| page_count | INTEGER | no |  |
| status | VARCHAR | no |  |
| text_excerpt | TEXT | no |  |
| has_text | BOOLEAN | no |  |
| drawing_number | VARCHAR | no |  |
| revision | VARCHAR | no |  |
| meta | JSONB | no |  |
| meta_confidence | FLOAT | no |  |
| meta_confirmed | BOOLEAN | no |  |
| confirmed_by | INTEGER | yes | FK -> users.id |
| duplicate_of_id | INTEGER | yes | FK -> drawing_files.id |
| first_seen_at | DATETIME | no |  |
| last_seen_at | DATETIME | no |  |
| missing_since | DATETIME | yes |  |
| replaced_by_id | INTEGER | yes | FK -> drawing_files.id |

## order_drawing_folders

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_id | INTEGER | no | FK -> orders.id |
| folder_id | INTEGER | no | FK -> drawing_folders.id |
| subpath | VARCHAR | no |  |
| linked_by | INTEGER | yes | FK -> users.id |
| linked_at | DATETIME | no |  |

## component_drawings

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK -> components.id |
| drawing_file_id | INTEGER | no | FK -> drawing_files.id |
| is_active | BOOLEAN | no |  |
| linked_by | INTEGER | yes | FK -> users.id |
| linked_at | DATETIME | no |  |
| superseded_at | DATETIME | yes |  |
| superseded_by | INTEGER | yes | FK -> users.id |
| reason | TEXT | no |  |
| review_note | TEXT | no |  |

## component_processes

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK -> components.id |
| process_id | INTEGER | no | FK -> processes.id |
| sequence | INTEGER | no |  |
| is_enabled | BOOLEAN | no |  |
| required_qty | INTEGER | no |  |
| completed_qty | INTEGER | no |  |
| rejected_qty | INTEGER | no |  |
| rework_qty | INTEGER | no |  |
| written_off_qty | INTEGER | no |  |
| status | VARCHAR | no |  |
| assigned_user_id | INTEGER | yes | FK -> users.id |
| machine_id | INTEGER | yes | FK -> machines.id |
| started_at | DATETIME | yes |  |
| completed_at | DATETIME | yes |  |
| notes | TEXT | no |  |
| claimed_at | DATETIME | yes |  |
| cancel_reason | TEXT | no |  |
| dependency_override_by | INTEGER | yes | FK -> users.id |
| requirement | VARCHAR | no |  |
| skip_reason | TEXT | no |  |
| skipped_by | INTEGER | yes | FK -> users.id |
| skipped_at | DATETIME | yes |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## component_revisions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK -> components.id |
| revision_no | INTEGER | no |  |
| source | VARCHAR | no |  |
| session_id | INTEGER | yes | FK -> excel_import_sessions.id |
| changed_by | INTEGER | yes | FK -> users.id |
| snapshot | JSONB | no |  |
| changes | JSONB | no |  |
| note | TEXT | no |  |
| created_at | DATETIME | no |  |

## excel_import_changes

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| session_id | INTEGER | no | FK -> excel_import_sessions.id |
| row_no | INTEGER | yes |  |
| category | VARCHAR | no |  |
| component_id | INTEGER | yes | FK -> components.id |
| part_number | VARCHAR | no |  |
| name | VARCHAR | no |  |
| data | JSONB | no |  |
| diffs | JSONB | no |  |
| warnings | JSONB | no |  |
| errors | JSONB | no |  |
| needs_decision | BOOLEAN | no |  |
| options | JSONB | no |  |
| resolution | VARCHAR | no |  |
| resolution_reason | TEXT | no |  |
| target_suborder_id | INTEGER | yes |  |
| link_component_id | INTEGER | yes |  |

## inspections

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK -> components.id |
| result | VARCHAR | no |  |
| inspector_id | INTEGER | yes | FK -> users.id |
| remarks | TEXT | no |  |
| rework_instructions | TEXT | no |  |
| quantity_checked | INTEGER | yes |  |
| created_at | DATETIME | no |  |

## inventory_transactions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| item_id | INTEGER | no | FK -> inventory_items.id |
| kind | VARCHAR | no |  |
| qty_delta | NUMERIC | no |  |
| weight_delta_kg | NUMERIC | no |  |
| reserved_delta | NUMERIC | no |  |
| qty_after | NUMERIC | no |  |
| weight_after_kg | NUMERIC | no |  |
| reserved_after | NUMERIC | no |  |
| user_id | INTEGER | yes | FK -> users.id |
| reference_type | VARCHAR | no |  |
| reference_id | INTEGER | yes |  |
| note | TEXT | no |  |
| client_op_id | VARCHAR | yes | unique |
| department_id | INTEGER | yes | FK -> departments.id |
| employee_id | INTEGER | yes | FK -> users.id |
| order_id | INTEGER | yes | FK -> orders.id |
| component_id | INTEGER | yes | FK -> components.id |
| purpose | TEXT | no |  |
| supplier | VARCHAR | no |  |
| purchase_reference | VARCHAR | no |  |
| created_at | DATETIME | no |  |

## material_reservations

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| item_id | INTEGER | no | FK -> inventory_items.id |
| component_id | INTEGER | no | FK -> components.id |
| quantity | NUMERIC | no |  |
| consumed | NUMERIC | no |  |
| status | VARCHAR | no |  |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

## order_events

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_id | INTEGER | no | FK -> orders.id |
| process_id | INTEGER | yes | FK -> processes.id |
| component_id | INTEGER | yes | FK -> components.id |
| kind | VARCHAR | no |  |
| actor_user_id | INTEGER | yes | FK -> users.id |
| whole_order | BOOLEAN | no |  |
| summary | JSONB | no |  |
| remarks | TEXT | no |  |
| event_key | VARCHAR | yes |  |
| created_at | DATETIME | no |  |

## part_labels

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| order_id | INTEGER | no | FK -> orders.id |
| component_id | INTEGER | no | FK -> components.id |
| token | VARCHAR | no |  |
| alias_of_id | INTEGER | yes | FK -> part_labels.id |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |
| print_count | INTEGER | no |  |
| last_printed_at | DATETIME | yes |  |

## workflow_history

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_id | INTEGER | no | FK -> components.id |
| user_id | INTEGER | yes | FK -> users.id |
| action | VARCHAR | no |  |
| detail | JSONB | no |  |
| created_at | DATETIME | no |  |

## assignment_overrides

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

## production_logs

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| user_id | INTEGER | no | FK -> users.id |
| machine_id | INTEGER | yes | FK -> machines.id |
| completed_delta | INTEGER | no |  |
| rejected_delta | INTEGER | no |  |
| rework_delta | INTEGER | no |  |
| rejection_mode | VARCHAR | no |  |
| status_after | VARCHAR | no |  |
| xp_awarded | INTEGER | no |  |
| note | TEXT | no |  |
| override_overproduction | BOOLEAN | no |  |
| client_op_id | VARCHAR | yes | unique |
| created_at | DATETIME | no |  |

## task_contributions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| user_id | INTEGER | no | FK -> users.id |
| share_pct | INTEGER | no |  |
| role | VARCHAR | no |  |
| status | VARCHAR | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| created_at | DATETIME | no |  |

## task_department_access

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| department_id | INTEGER | no | FK -> departments.id |
| reason | TEXT | no |  |
| added_by | INTEGER | yes | FK -> users.id |
| added_at | DATETIME | no |  |
| removed_by | INTEGER | yes | FK -> users.id |
| removed_at | DATETIME | yes |  |
| removed_reason | TEXT | no |  |

## task_participants

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| component_process_id | INTEGER | no | FK -> component_processes.id |
| user_id | INTEGER | no | FK -> users.id |
| joined_via | VARCHAR | no |  |
| shared_by_user_id | INTEGER | yes | FK -> users.id |
| joined_at | DATETIME | no |  |

## anomaly_records

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| kind | VARCHAR | no |  |
| severity | VARCHAR | no |  |
| user_id | INTEGER | yes | FK -> users.id |
| production_log_id | INTEGER | yes | FK -> production_logs.id |
| component_process_id | INTEGER | yes | FK -> component_processes.id |
| message | TEXT | no |  |
| details | JSONB | no |  |
| status | VARCHAR | no |  |
| reviewed_by | INTEGER | yes | FK -> users.id |
| reviewed_at | DATETIME | yes |  |
| review_note | TEXT | no |  |
| created_at | DATETIME | no |  |

## production_corrections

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
| error_class | VARCHAR | no |  |
| status | VARCHAR | no |  |
| decided_by | INTEGER | yes | FK -> users.id |
| decided_at | DATETIME | yes |  |
| decision_note | TEXT | no |  |
| reversal_log_id | INTEGER | yes | FK -> production_logs.id |
| xp_delta | INTEGER | no |  |
| material_adjustment_needed | BOOLEAN | no |  |
| created_at | DATETIME | no |  |

## xp_transactions

| Column | Type | Null | Notes |
|---|---|---|---|
| id | INTEGER | no | PK |
| user_id | INTEGER | no | FK -> users.id |
| bucket | VARCHAR | no |  |
| kind | VARCHAR | no |  |
| amount | INTEGER | no |  |
| production_log_id | INTEGER | yes | FK -> production_logs.id |
| group_id | VARCHAR | yes |  |
| reason | TEXT | no |  |
| details | JSONB | no |  |
| created_by | INTEGER | yes | FK -> users.id |
| idempotency_key | VARCHAR | yes | unique |
| created_at | DATETIME | no |  |


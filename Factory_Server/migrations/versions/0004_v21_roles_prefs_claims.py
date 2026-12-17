"""v2.1: exactly three roles, employee preferences/availability, task claiming, process time standards

Data-preserving: supervisors become employees (same user rows, tasks, history, XP); the 'worker' role is renamed
'employee'; nothing is deleted except the now-unused 'supervisor' role row.

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    # ---- roles --------------------------------------------------------------------------------------
    sup = conn.execute(sa.text("select id from roles where name='supervisor'")).scalar()
    wrk = conn.execute(sa.text("select id from roles where name='worker'")).scalar()
    emp = conn.execute(sa.text("select id from roles where name='employee'")).scalar()
    if wrk is not None and emp is None:
        conn.execute(sa.text("update roles set name='employee' where id=:i"), {"i": wrk})
        emp = wrk
    elif wrk is not None and emp is not None:  # unusual: both exist - fold worker into employee
        conn.execute(sa.text("update users set role_id=:e where role_id=:w"), {"e": emp, "w": wrk})
        conn.execute(sa.text("delete from roles where id=:w"), {"w": wrk})
    if sup is not None:
        if emp is None:  # no worker role existed: the supervisor role becomes the employee role, then is trimmed below
            conn.execute(sa.text("update roles set name='employee', rank=10 where id=:s"), {"s": sup})
            emp = sup
            sup = None
    if sup is not None:
        ids = [r[0] for r in conn.execute(sa.text("select id from users where role_id=:s"), {"s": sup})]
        for uid in ids:
            conn.execute(sa.text(
                "insert into audit_logs (user_id, action, entity, entity_id, detail) "
                "values (null, 'user.role_migrated', 'user', :u, cast(:d as jsonb))"),
                {"u": str(uid), "d": '{"from": "supervisor", "to": "employee", "migration": "0004"}'})
        conn.execute(sa.text("update users set role_id=:e where role_id=:s"), {"e": emp, "s": sup})
        conn.execute(sa.text("delete from roles where id=:s"), {"s": sup})  # role_permissions rows cascade
    # ---- employees ----------------------------------------------------------------------------------
    op.add_column('employees', sa.Column('availability', sa.String(20), nullable=False, server_default='available'))
    op.add_column('employees', sa.Column('auto_assign_enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')))
    op.add_column('employees', sa.Column('max_active_tasks', sa.Integer(), nullable=False, server_default='5'))
    op.create_table('employee_task_preferences',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('process_id', sa.Integer(), sa.ForeignKey('processes.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('level', sa.String(10), nullable=False))
    op.create_index('uq_pref_one_primary', 'employee_task_preferences', ['user_id'], unique=True,
                    postgresql_where=sa.text("level = 'primary'"))
    op.create_index('uq_pref_one_secondary', 'employee_task_preferences', ['user_id'], unique=True,
                    postgresql_where=sa.text("level = 'secondary'"))
    op.create_check_constraint('ck_pref_level', 'employee_task_preferences', "level in ('primary','secondary','other')")
    op.create_check_constraint('ck_employee_availability', 'employees',
                               "availability in ('available','working','on_break','on_leave','unavailable')")
    op.create_check_constraint('ck_employee_max_active', 'employees', "max_active_tasks >= 1")
    # ---- processes / tasks --------------------------------------------------------------------------
    op.add_column('processes', sa.Column('std_minutes_per_piece', sa.Numeric(8, 2), nullable=False, server_default='1.00'))
    op.add_column('component_processes', sa.Column('claimed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('component_processes', sa.Column('cancel_reason', sa.Text(), nullable=False, server_default=''))


def downgrade():
    op.drop_column('component_processes', 'cancel_reason')
    op.drop_column('component_processes', 'claimed_at')
    op.drop_column('processes', 'std_minutes_per_piece')
    op.drop_constraint('ck_employee_max_active', 'employees')
    op.drop_constraint('ck_employee_availability', 'employees')
    op.drop_table('employee_task_preferences')
    op.drop_column('employees', 'max_active_tasks')
    op.drop_column('employees', 'auto_assign_enabled')
    op.drop_column('employees', 'availability')
    # Roles are not un-merged on downgrade (supervisor accounts stay employees); 'employee' is renamed back.
    op.get_bind().execute(sa.text("update roles set name='worker' where name='employee'"))

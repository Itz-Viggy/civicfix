"""Store user feedback and session quotas."""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    # The initial migration builds from the current metadata on a fresh install.
    session_columns = {column['name'] for column in inspector.get_columns('sessions')}
    if 'feedback_window_start' not in session_columns:
        op.add_column('sessions', sa.Column('feedback_window_start', sa.Float()))
    if 'feedback_count' not in session_columns:
        op.add_column('sessions', sa.Column('feedback_count', sa.Integer(), nullable=False, server_default='0'))
    if inspector.has_table('feedback'):
        return
    op.create_table(
        'feedback',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('created_at', sa.Float(), nullable=False),
        sa.Column('simulated', sa.Boolean(), nullable=False),
        sa.Column('job_id', sa.String(), sa.ForeignKey('analysis_jobs.id', ondelete='SET NULL')),
        sa.Column('draft_id', sa.String(), sa.ForeignKey('drafts.id', ondelete='SET NULL')),
        sa.Column('verdict', sa.String()),
        sa.Column('predicted_category', sa.String()),
        sa.Column('suggested_category', sa.String()),
        sa.Column('model_id', sa.String()),
        sa.Column('model_revision', sa.String()),
        sa.Column('prompt_version', sa.String()),
        sa.Column('rating', sa.Integer()),
        sa.Column('comment', sa.Text()),
        sa.UniqueConstraint('job_id', 'kind', name='uq_feedback_job_kind'),
        sa.UniqueConstraint('draft_id', 'kind', name='uq_feedback_draft_kind'),
    )
    op.create_index('ix_feedback_created_at', 'feedback', ['created_at'])


def downgrade():
    op.drop_table('feedback')
    op.drop_column('sessions', 'feedback_count')
    op.drop_column('sessions', 'feedback_window_start')

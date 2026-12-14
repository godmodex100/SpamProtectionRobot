"""group dashboard

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-14 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'chat_dashboard_settings',
        sa.Column('chat_id', sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column('welcome_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('goodbye_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('welcome_text', sa.Text(), nullable=True),
        sa.Column('goodbye_text', sa.Text(), nullable=True),
        sa.Column('welcome_buttons', JSONB(), nullable=True),
        sa.Column('goodbye_buttons', JSONB(), nullable=True),
        sa.Column('recurring_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('custom_commands_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('custom_commands', JSONB(), nullable=True),
        sa.Column('rules_text', sa.Text(), nullable=True),
        sa.Column('language', sa.Text(), server_default=sa.text("'en'"), nullable=False),
        sa.Column('ai_spam_scan_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('spam_action', sa.Text(), server_default=sa.text("'delete'"), nullable=False),
        sa.Column('spam_sensitivity', sa.SmallInteger(), server_default=sa.text('50'), nullable=False),
        sa.Column('nsfw_action', sa.Text(), server_default=sa.text("'delete'"), nullable=False),
        sa.Column('scan_photos', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_stickers', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_gifs', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_videos', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('moderation', JSONB(), nullable=True),
        sa.PrimaryKeyConstraint('chat_id'),
    )
    op.create_table(
        'panel_edit_sessions',
        sa.Column('token', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('module', sa.Text(), nullable=False),
        sa.Column('field', sa.Text(), nullable=False),
        sa.Column('state', JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('token'),
    )
    op.create_index('ix_panel_edit_sessions_expires_at', 'panel_edit_sessions', ['expires_at'])
    op.create_table(
        'panel_proof_tokens',
        sa.Column('token', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('token'),
    )
    op.create_index('ix_panel_proof_tokens_expires_at', 'panel_proof_tokens', ['expires_at'])


def downgrade():
    op.drop_index('ix_panel_proof_tokens_expires_at', table_name='panel_proof_tokens')
    op.drop_table('panel_proof_tokens')
    op.drop_index('ix_panel_edit_sessions_expires_at', table_name='panel_edit_sessions')
    op.drop_table('panel_edit_sessions')
    op.drop_table('chat_dashboard_settings')

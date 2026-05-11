"""Add shop categories and theme support

Revision ID: 014_shop_categories_themes
Revises: 013_family_creator_super_admin
Create Date: 2026-05-09 03:35:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text


revision = "014_shop_categories_themes"
down_revision = "013_family_creator_super_admin"
branch_labels = None
depends_on = None


PURPLE_THEME_KEY = "purple-dream"
PURPLE_THEME_IMAGE = "/assets/themes/purple-dream-theme-preview.png"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    product_columns = {column["name"] for column in inspector.get_columns("point_products")}
    user_columns = {column["name"] for column in inspector.get_columns("users")}

    if "category" not in product_columns:
        op.add_column("point_products", sa.Column("category", sa.String(length=20), nullable=False, server_default="family"))
    if "item_type" not in product_columns:
        op.add_column("point_products", sa.Column("item_type", sa.String(length=20), nullable=False, server_default="reward"))
    if "theme_key" not in product_columns:
        op.add_column("point_products", sa.Column("theme_key", sa.String(length=50), nullable=True))
    if "active_theme_key" not in user_columns:
        op.add_column("users", sa.Column("active_theme_key", sa.String(length=50), nullable=False, server_default="classic"))

    # Existing manual products are family rewards. Only the built-in theme is a system product.
    bind.execute(text("""
        UPDATE point_products
        SET category = 'family', item_type = 'reward', theme_key = NULL
        WHERE NOT (
            category = 'system'
            AND item_type = 'theme'
            AND theme_key = CAST(:theme_key AS VARCHAR)
        )
    """), {"theme_key": PURPLE_THEME_KEY})

    # Seed the built-in purple dream theme once per existing family.
    bind.execute(text("""
        INSERT INTO point_products (
            family_id, name, description, points_price, stock, image_url,
            category, item_type, theme_key, created_by, is_active, created_at
        )
        SELECT
            f.id,
            '紫色梦幻主题',
            '紫色渐变、星光玻璃卡片和梦幻月光氛围的高级主题。购买后可在设置里切换。',
            388,
            NULL,
            CAST(:image_url AS VARCHAR),
            'system',
            'theme',
            CAST(:theme_key AS VARCHAR),
            COALESCE(f.created_by, (
                SELECT u.id FROM users u
                WHERE u.family_id = f.id
                ORDER BY u.created_at ASC, u.id ASC
                LIMIT 1
            )),
            TRUE,
            CURRENT_TIMESTAMP
        FROM families f
        WHERE COALESCE(f.created_by, (
            SELECT u.id FROM users u
            WHERE u.family_id = f.id
            ORDER BY u.created_at ASC, u.id ASC
            LIMIT 1
        )) IS NOT NULL
        AND NOT EXISTS (
            SELECT 1 FROM point_products p
            WHERE p.family_id = f.id
              AND p.category = 'system'
              AND p.item_type = 'theme'
              AND p.theme_key = CAST(:theme_key AS VARCHAR)
        )
    """), {"theme_key": PURPLE_THEME_KEY, "image_url": PURPLE_THEME_IMAGE})


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    product_columns = {column["name"] for column in inspector.get_columns("point_products")}
    user_columns = {column["name"] for column in inspector.get_columns("users")}

    if "active_theme_key" in user_columns:
        op.drop_column("users", "active_theme_key")
    if "theme_key" in product_columns:
        # Remove dependent purchases first so downgrades do not violate the FK.
        bind.execute(text("""
            DELETE FROM purchases
            WHERE product_id IN (
                SELECT id FROM point_products
                WHERE category = 'system' AND item_type = 'theme' AND theme_key = CAST(:theme_key AS VARCHAR)
            )
        """), {"theme_key": PURPLE_THEME_KEY})
        bind.execute(text("DELETE FROM point_products WHERE category = 'system' AND item_type = 'theme' AND theme_key = CAST(:theme_key AS VARCHAR)"), {"theme_key": PURPLE_THEME_KEY})
        op.drop_column("point_products", "theme_key")
    if "item_type" in product_columns:
        op.drop_column("point_products", "item_type")
    if "category" in product_columns:
        op.drop_column("point_products", "category")

"""
Unit tests for the public post-template handlers.

Covers:
  handler_list_active_templates  — only is_public=True templates returned
  handler_get_active_template    — lookup by template_uq_id; 404 when absent or private
"""
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from tests.conftest import make_mock_db, make_scalar_result


# ---------------------------------------------------------------------------
# Local helpers
# ---------------------------------------------------------------------------

def make_scalars_all_result(items):
    """Mock db.execute() result for queries ending in .scalars().all()."""
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = items
    return mock_result


def make_template(
    id=1,
    template_uq_id="tmpl-general",
    name="General Update",
    description="A general post template",
    icon="file-text",
    blocks=None,
    is_public=True,
):
    tmpl = MagicMock()
    tmpl.id = id
    tmpl.template_uq_id = template_uq_id
    tmpl.name = name
    tmpl.description = description
    tmpl.icon = icon
    tmpl.blocks = blocks if blocks is not None else []
    tmpl.is_public = is_public
    tmpl.created_at = datetime(2024, 1, 1, 0, 0, 0)
    tmpl.updated_at = datetime(2024, 1, 2, 0, 0, 0)
    return tmpl


# ===========================================================================
# handler_list_active_templates
# ===========================================================================

class TestHandlerListActiveTemplates:

    @pytest.mark.asyncio
    async def test_returns_public_templates(self):
        """List handler returns the templates the DB query provides (public only by WHERE clause)."""
        from social.post_templates.handler_social_post_templates_list import handler_list_active_templates

        t1 = make_template(id=1, template_uq_id="tmpl-a", name="Alpha", is_public=True)
        t2 = make_template(id=2, template_uq_id="tmpl-b", name="Beta", is_public=True)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalars_all_result([t1, t2]))

        result = await handler_list_active_templates(db)

        assert result.status.value == "success"
        assert len(result.data) == 2
        names = {d["name"] for d in result.data}
        assert names == {"Alpha", "Beta"}

    @pytest.mark.asyncio
    async def test_returns_empty_list_when_no_public_templates(self):
        """Returns empty data list when no public templates exist."""
        from social.post_templates.handler_social_post_templates_list import handler_list_active_templates

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalars_all_result([]))

        result = await handler_list_active_templates(db)

        assert result.status.value == "success"
        assert result.data == []

    @pytest.mark.asyncio
    async def test_each_item_has_expected_shape(self):
        """Every item in the list contains all public-facing fields."""
        from social.post_templates.handler_social_post_templates_list import handler_list_active_templates

        tmpl = make_template(
            template_uq_id="tmpl-shaped",
            name="Shape",
            description="desc",
            icon="circle",
            blocks=[{"type": "text"}],
            is_public=True,
        )
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalars_all_result([tmpl]))

        result = await handler_list_active_templates(db)

        expected_keys = {
            "template_uq_id", "name", "description", "icon",
            "blocks", "is_public", "created_at", "updated_at",
        }
        assert set(result.data[0].keys()) == expected_keys

    @pytest.mark.asyncio
    async def test_db_error_raises_500(self):
        """DB failure raises HTTP 500, not an uncaught exception."""
        from social.post_templates.handler_social_post_templates_list import handler_list_active_templates

        db = make_mock_db()
        db.execute = AsyncMock(side_effect=SQLAlchemyError("timeout"))

        with pytest.raises(HTTPException) as exc:
            await handler_list_active_templates(db)

        assert exc.value.status_code == 500


# ===========================================================================
# handler_get_active_template
# ===========================================================================

class TestHandlerGetActiveTemplate:

    @pytest.mark.asyncio
    async def test_returns_public_template_by_uq_id(self):
        """Correctly returns the matching public template."""
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        tmpl = make_template(template_uq_id="tmpl-pub", is_public=True)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        result = await handler_get_active_template("tmpl-pub", db)

        assert result.status.value == "success"
        assert result.data["template_uq_id"] == "tmpl-pub"
        assert result.data["is_public"] is True

    @pytest.mark.asyncio
    async def test_raises_404_for_unknown_template_uq_id(self):
        """Returns 404 when no template with that ID exists."""
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(None))

        with pytest.raises(HTTPException) as exc:
            await handler_get_active_template("tmpl-ghost", db)

        assert exc.value.status_code == 404
        assert "tmpl-ghost" in exc.value.detail

    @pytest.mark.asyncio
    async def test_raises_404_when_private_template_is_filtered(self):
        """
        A private template is excluded by the WHERE is_public=True clause.
        The handler receives None from the DB and must raise 404 — it must
        never expose the private template's data.
        """
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        # Simulate the DB returning nothing (private template filtered by WHERE clause)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(None))

        with pytest.raises(HTTPException) as exc:
            await handler_get_active_template("tmpl-private", db)

        assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_response_data_has_expected_shape(self):
        """Single-template response contains exactly the expected keys."""
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        tmpl = make_template(
            template_uq_id="tmpl-xyz",
            name="Shaped",
            description="d",
            icon="star",
            blocks=[{"type": "image"}],
            is_public=True,
        )
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        result = await handler_get_active_template("tmpl-xyz", db)

        expected_keys = {
            "template_uq_id", "name", "description", "icon",
            "blocks", "is_public", "created_at", "updated_at",
        }
        assert set(result.data.keys()) == expected_keys
        assert result.data["blocks"] == [{"type": "image"}]

    @pytest.mark.asyncio
    async def test_response_does_not_expose_deprecated_fields(self):
        """slug / is_system / is_active / is_deleted must not appear in the response."""
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        tmpl = make_template(template_uq_id="tmpl-clean", is_public=True)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        result = await handler_get_active_template("tmpl-clean", db)

        forbidden = {"slug", "is_system", "is_active", "is_deleted"}
        assert not forbidden & set(result.data.keys()), (
            f"Deprecated fields in response: {forbidden & set(result.data.keys())}"
        )

    @pytest.mark.asyncio
    async def test_db_error_raises_500(self):
        """DB failure raises HTTP 500."""
        from social.post_templates.handler_social_post_templates_list import handler_get_active_template

        db = make_mock_db()
        db.execute = AsyncMock(side_effect=SQLAlchemyError("connection reset"))

        with pytest.raises(HTTPException) as exc:
            await handler_get_active_template("tmpl-x", db)

        assert exc.value.status_code == 500

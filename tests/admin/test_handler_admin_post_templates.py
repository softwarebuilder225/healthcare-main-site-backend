"""
Unit tests for kitsa_admin handler_admin_post_templates.

Covers all five handlers:
  handler_list_templates   — admin sees every template regardless of is_public
  handler_get_template     — lookup by template_uq_id, 404 when missing
  handler_create_template  — creates, commits, refreshes; validates schema
  handler_update_template  — partial & full update; 404 guard; rollback on error
  handler_delete_template  — hard delete; 404 guard; rollback on error

Also tests the _serialize helper for edge cases (None blocks, None timestamps).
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
# handler_list_templates
# ===========================================================================

class TestHandlerListTemplates:

    @pytest.mark.asyncio
    async def test_returns_all_templates_regardless_of_visibility(self):
        """Admin list returns both public and private templates."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_list_templates

        t1 = make_template(id=1, is_public=True)
        t2 = make_template(id=2, template_uq_id="tmpl-private", name="Private", is_public=False)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalars_all_result([t1, t2]))

        result = await handler_list_templates(db)

        assert result.status.value == "success"
        assert len(result.data) == 2

    @pytest.mark.asyncio
    async def test_returns_empty_list_when_no_templates_exist(self):
        """Admin list returns empty data list when no templates exist."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_list_templates

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalars_all_result([]))

        result = await handler_list_templates(db)

        assert result.status.value == "success"
        assert result.data == []

    @pytest.mark.asyncio
    async def test_db_error_raises_500(self):
        """DB failure raises HTTP 500."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_list_templates

        db = make_mock_db()
        db.execute = AsyncMock(side_effect=SQLAlchemyError("connection lost"))

        with pytest.raises(HTTPException) as exc:
            await handler_list_templates(db)

        assert exc.value.status_code == 500


# ===========================================================================
# handler_get_template
# ===========================================================================

class TestHandlerGetTemplate:

    @pytest.mark.asyncio
    async def test_returns_template_when_found(self):
        """Fetching by template_uq_id returns serialized template."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_get_template

        tmpl = make_template(template_uq_id="tmpl-abc")
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        result = await handler_get_template("tmpl-abc", db)

        assert result.status.value == "success"
        assert result.data["template_uq_id"] == "tmpl-abc"

    @pytest.mark.asyncio
    async def test_raises_404_when_not_found(self):
        """Unknown template_uq_id raises HTTP 404 with helpful message."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_get_template

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(None))

        with pytest.raises(HTTPException) as exc:
            await handler_get_template("tmpl-nonexistent", db)

        assert exc.value.status_code == 404
        assert "tmpl-nonexistent" in exc.value.detail

    @pytest.mark.asyncio
    async def test_serialize_returns_all_expected_keys(self):
        """Serialized response contains exactly the expected top-level keys."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_get_template

        tmpl = make_template(
            template_uq_id="tmpl-xyz",
            name="My Template",
            description="Desc",
            icon="star",
            blocks=[{"type": "text", "content": "Hello"}],
            is_public=True,
        )
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        result = await handler_get_template("tmpl-xyz", db)

        expected_keys = {
            "template_uq_id", "name", "description", "icon",
            "blocks", "is_public", "created_at", "updated_at",
        }
        assert set(result.data.keys()) == expected_keys
        assert result.data["blocks"] == [{"type": "text", "content": "Hello"}]
        assert result.data["is_public"] is True


# ===========================================================================
# handler_create_template
# ===========================================================================

class TestHandlerCreateTemplate:

    @pytest.mark.asyncio
    async def test_create_commits_and_refreshes(self):
        """Creating a template calls commit() and refresh()."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_create_template, PostTemplateCreateRequest,
        )

        db = make_mock_db()
        req = PostTemplateCreateRequest(
            name="Trial Announcement",
            description="For trial posts",
            icon="flask",
            blocks=[{"type": "text"}],
            is_public=True,
        )

        result = await handler_create_template(req, admin_user_id=1, db=db)

        assert result.status.value == "success"
        db.add.assert_called_once()
        db.commit.assert_awaited_once()
        db.refresh.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_create_sets_created_by_and_updated_by(self):
        """admin_user_id is assigned to created_by and updated_by on the model."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_create_template, PostTemplateCreateRequest,
        )

        db = make_mock_db()
        captured = []

        original_add = db.add
        def capture(obj):
            captured.append(obj)
        db.add = MagicMock(side_effect=capture)

        req = PostTemplateCreateRequest(name="Ownership Test")
        await handler_create_template(req, admin_user_id=42, db=db)

        assert len(captured) == 1
        assert captured[0].created_by == 42
        assert captured[0].updated_by == 42

    @pytest.mark.asyncio
    async def test_create_db_error_rolls_back_and_raises_500(self):
        """DB error during commit triggers rollback and raises HTTP 500."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_create_template, PostTemplateCreateRequest,
        )

        db = make_mock_db()
        db.commit = AsyncMock(side_effect=SQLAlchemyError("disk full"))

        req = PostTemplateCreateRequest(name="Failing Template")

        with pytest.raises(HTTPException) as exc:
            await handler_create_template(req, admin_user_id=1, db=db)

        assert exc.value.status_code == 500
        db.rollback.assert_awaited_once()

    def test_schema_rejects_empty_name(self):
        """name must be at least 1 character — Pydantic validation."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateCreateRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PostTemplateCreateRequest(name="")

    def test_schema_rejects_name_over_255_chars(self):
        """name exceeding 255 chars fails Pydantic validation."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateCreateRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PostTemplateCreateRequest(name="x" * 256)

    def test_schema_rejects_icon_over_512_chars(self):
        """icon exceeding 512 chars fails Pydantic validation."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateCreateRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PostTemplateCreateRequest(name="Valid", icon="x" * 513)

    def test_schema_defaults_is_public_to_true(self):
        """is_public defaults to True when not specified."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateCreateRequest

        req = PostTemplateCreateRequest(name="My Template")
        assert req.is_public is True

    def test_schema_defaults_blocks_to_empty_list(self):
        """blocks defaults to an empty list when not provided."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateCreateRequest

        req = PostTemplateCreateRequest(name="No Blocks")
        assert req.blocks == []


# ===========================================================================
# handler_update_template
# ===========================================================================

class TestHandlerUpdateTemplate:

    @pytest.mark.asyncio
    async def test_update_all_fields(self):
        """All provided fields are applied to the template model."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_update_template, PostTemplateUpdateRequest,
        )

        tmpl = make_template(template_uq_id="tmpl-1", name="Old Name", is_public=True)
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        req = PostTemplateUpdateRequest(
            name="New Name",
            description="Updated desc",
            icon="new-icon",
            blocks=[{"type": "image"}],
            is_public=False,
        )

        result = await handler_update_template("tmpl-1", req, admin_user_id=42, db=db)

        assert result.status.value == "success"
        assert tmpl.name == "New Name"
        assert tmpl.description == "Updated desc"
        assert tmpl.icon == "new-icon"
        assert tmpl.blocks == [{"type": "image"}]
        assert tmpl.is_public is False
        assert tmpl.updated_by == 42
        db.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_partial_update_leaves_other_fields_untouched(self):
        """Fields omitted from the request are not overwritten."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_update_template, PostTemplateUpdateRequest,
        )

        tmpl = make_template(template_uq_id="tmpl-2", name="Original", icon="star", is_public=True)
        original_icon = tmpl.icon
        original_is_public = tmpl.is_public
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))

        req = PostTemplateUpdateRequest(name="Only Name Changed")
        await handler_update_template("tmpl-2", req, admin_user_id=1, db=db)

        assert tmpl.icon == original_icon
        assert tmpl.is_public == original_is_public

    @pytest.mark.asyncio
    async def test_update_raises_404_when_template_not_found(self):
        """Updating a non-existent template raises HTTP 404."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_update_template, PostTemplateUpdateRequest,
        )

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(None))

        with pytest.raises(HTTPException) as exc:
            await handler_update_template(
                "tmpl-ghost", PostTemplateUpdateRequest(name="X"), admin_user_id=1, db=db
            )

        assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_update_db_error_rolls_back_and_raises_500(self):
        """DB error during update commit triggers rollback and raises HTTP 500."""
        from kitsa_admin.post_templates.handler_admin_post_templates import (
            handler_update_template, PostTemplateUpdateRequest,
        )

        tmpl = make_template(template_uq_id="tmpl-3")
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))
        db.commit = AsyncMock(side_effect=SQLAlchemyError("lock timeout"))

        with pytest.raises(HTTPException) as exc:
            await handler_update_template(
                "tmpl-3", PostTemplateUpdateRequest(name="New"), admin_user_id=1, db=db
            )

        assert exc.value.status_code == 500
        db.rollback.assert_awaited_once()

    def test_update_schema_rejects_name_over_255_chars(self):
        """name too long fails Pydantic validation on the update schema too."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateUpdateRequest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            PostTemplateUpdateRequest(name="x" * 256)

    def test_update_schema_allows_all_fields_none(self):
        """A no-op update request (all None) is valid — caller may omit all fields."""
        from kitsa_admin.post_templates.handler_admin_post_templates import PostTemplateUpdateRequest

        req = PostTemplateUpdateRequest()
        assert req.name is None
        assert req.description is None
        assert req.icon is None
        assert req.blocks is None
        assert req.is_public is None


# ===========================================================================
# handler_delete_template
# ===========================================================================

class TestHandlerDeleteTemplate:

    @pytest.mark.asyncio
    async def test_delete_hard_deletes_and_commits(self):
        """Deleting calls db.delete() with the ORM object and then commits."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_delete_template

        tmpl = make_template(template_uq_id="tmpl-bye")
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))
        db.delete = AsyncMock()

        result = await handler_delete_template("tmpl-bye", admin_user_id=7, db=db)

        assert result.status.value == "success"
        assert result.data["template_uq_id"] == "tmpl-bye"
        db.delete.assert_awaited_once_with(tmpl)
        db.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_delete_raises_404_when_template_not_found(self):
        """Deleting a non-existent template raises HTTP 404."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_delete_template

        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(None))

        with pytest.raises(HTTPException) as exc:
            await handler_delete_template("tmpl-missing", admin_user_id=1, db=db)

        assert exc.value.status_code == 404
        assert "tmpl-missing" in exc.value.detail

    @pytest.mark.asyncio
    async def test_delete_db_error_rolls_back_and_raises_500(self):
        """DB error during delete triggers rollback and raises HTTP 500."""
        from kitsa_admin.post_templates.handler_admin_post_templates import handler_delete_template

        tmpl = make_template(template_uq_id="tmpl-fail")
        db = make_mock_db()
        db.execute = AsyncMock(return_value=make_scalar_result(tmpl))
        db.delete = AsyncMock()
        db.commit = AsyncMock(side_effect=SQLAlchemyError("constraint violation"))

        with pytest.raises(HTTPException) as exc:
            await handler_delete_template("tmpl-fail", admin_user_id=1, db=db)

        assert exc.value.status_code == 500
        db.rollback.assert_awaited_once()


# ===========================================================================
# _serialize helper edge cases
# ===========================================================================

class TestSerialize:

    def test_none_blocks_serializes_to_empty_list(self):
        """_serialize returns [] for blocks when the column value is None."""
        from kitsa_admin.post_templates.handler_admin_post_templates import _serialize

        tmpl = make_template()
        tmpl.blocks = None  # force None (overrides MagicMock default)
        result = _serialize(tmpl)

        assert result["blocks"] == []

    def test_created_at_serializes_to_iso_string(self):
        """created_at datetime serializes to an ISO 8601 string."""
        from kitsa_admin.post_templates.handler_admin_post_templates import _serialize

        tmpl = make_template()
        result = _serialize(tmpl)

        assert isinstance(result["created_at"], str)
        assert result["created_at"] == "2024-01-01T00:00:00"

    def test_none_created_at_serializes_to_none(self):
        """None created_at is returned as None — no crash."""
        from kitsa_admin.post_templates.handler_admin_post_templates import _serialize

        tmpl = make_template()
        tmpl.created_at = None
        result = _serialize(tmpl)

        assert result["created_at"] is None

    def test_none_updated_at_serializes_to_none(self):
        """None updated_at is returned as None."""
        from kitsa_admin.post_templates.handler_admin_post_templates import _serialize

        tmpl = make_template()
        tmpl.updated_at = None
        result = _serialize(tmpl)

        assert result["updated_at"] is None

    def test_serialize_does_not_include_slug_or_system_flags(self):
        """Serialized output must NOT contain deprecated fields slug/is_system/is_active/is_deleted."""
        from kitsa_admin.post_templates.handler_admin_post_templates import _serialize

        tmpl = make_template()
        result = _serialize(tmpl)

        forbidden = {"slug", "is_system", "is_active", "is_deleted"}
        assert not forbidden & set(result.keys()), (
            f"Deprecated fields found in output: {forbidden & set(result.keys())}"
        )

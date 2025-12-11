from typing import Optional
from fastapi import APIRouter, Query

from common.db.dependencies     import DBSession
from common.auth.dependencies   import KitsaAdminContext, KitsaViewerContext
from common.models.api_models   import StandardResponse

# Question handlers
from kitsa_admin.site_org_questions.get.handler_manage_site_org_data_questions_list     import list_question_groups_handler, list_questions_handler, ListQuestionGroupsForm, ListQuestionsForm
from kitsa_admin.site_org_questions.write.handler_manage_site_org_data_questions_add    import add_question_group_handler, add_question_handler, AddQuestionGroupForm, AddQuestionForm
from kitsa_admin.site_org_questions.write.handler_manage_site_org_data_questions_delete import delete_question_group_handler, delete_question_handler, DeleteQuestionGroupForm, DeleteQuestionForm
from kitsa_admin.site_org_questions.write.handler_manage_site_org_data_questions_update import update_question_group_handler, update_question_handler, UpdateQuestionGroupForm, UpdateQuestionForm


# Create router for site organization questions management
manage_site_org_questions_router = APIRouter()


# -----------------------------------------
# Site Question Groups Management
# -----------------------------------------

@manage_site_org_questions_router.post("/groups/add", summary="Add Question Group")
async def add_question_group(
    form: AddQuestionGroupForm,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Add a new question group.
    
    - **form**: The question group form data
    """
    return await add_question_group_handler(form, db)


@manage_site_org_questions_router.get("/groups/list", summary="List Question Groups")
async def get_question_groups(
    db              : DBSession,
    user_context: KitsaViewerContext,  # Read access for manage routes
    name            : Optional[str] = Query(None, description="Filter by name (partial match)"),
    label           : Optional[str] = Query(None, description="Filter by label (partial match)"),
    is_active       : Optional[bool] = Query(None, description="Filter by active status"),
    is_public       : Optional[bool] = Query(None, description="Filter by public status"),
    page            : int = Query(0, description="Page number (0-based)"),
    limit           : int = Query(20, description="Max number of results"),
    sort_by         : str = Query("order", description="Sort field"),
    sort_dir        : str = Query("asc", description="Sort direction (asc/desc)")
) -> StandardResponse:
    """
    Get a paginated list of question groups with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name, order, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **name**: Filter by name (partial match)
    - **label**: Filter by label (partial match)
    - **is_active**: Filter by active status
    - **is_public**: Filter by public status
    """
    
    # Create the form object with the request parameters
    form = ListQuestionGroupsForm(
        name=name,
        label=label,
        is_active=is_active,
        is_public=is_public,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_question_groups_handler(form, db)


@manage_site_org_questions_router.put("/groups/update/{question_group_id}", summary="Update Question Group")
async def update_question_group(
    update_data: UpdateQuestionGroupForm,
    question_group_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Update a question group's information
    
    - **question_group_id**: Question group ID to update
    - **name**: Optional name to update
    - **label**: Optional label to update
    - **order**: Optional order to update
    - **is_active**: Optional active status to update
    - **is_public**: Optional public status to update
    """
    update_data.question_group_id = question_group_id
    
    return await update_question_group_handler(update_data, db)


@manage_site_org_questions_router.delete("/groups/delete/{question_group_id}", summary="Delete Question Group")
async def delete_question_group(
    question_group_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Delete a question group by its ID (also deletes all associated questions)
    
    - **question_group_id**: Question group ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteQuestionGroupForm(
        question_group_id=question_group_id
    )
    
    return await delete_question_group_handler(form, db)


# -----------------------------------------
# Site Questions Management
# -----------------------------------------

@manage_site_org_questions_router.post("/add", summary="Add Question")
async def add_question(
    form: AddQuestionForm,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Add a new question.
    
    - **form**: The question form data
    """
    return await add_question_handler(form, db)


@manage_site_org_questions_router.get("/list", summary="List Questions")
async def get_questions(
    db                  : DBSession,
    user_context: KitsaViewerContext,  # Read access for manage routes
    question_group_id   : Optional[int] = Query(None, description="Filter by question group ID"),
    name                : Optional[str] = Query(None, description="Filter by name (partial match)"),
    label               : Optional[str] = Query(None, description="Filter by label (partial match)"),
    category            : Optional[str] = Query(None, description="Filter by category (partial match)"),
    subcategory         : Optional[str] = Query(None, description="Filter by subcategory (partial match)"),
    form_field_type     : Optional[str] = Query(None, description="Filter by form field type"),
    answer_data_type    : Optional[str] = Query(None, description="Filter by answer data type"),
    is_required         : Optional[bool] = Query(None, description="Filter by required status"),
    is_active           : Optional[bool] = Query(None, description="Filter by active status"),
    page                : int = Query(0, description="Page number (0-based)"),
    limit               : int = Query(20, description="Max number of results"),
    sort_by             : str = Query("order", description="Sort field"),
    sort_dir            : str = Query("asc", description="Sort direction (asc/desc)")
) -> StandardResponse:
    """
    Get a paginated list of questions with filtering options.
    
    - **page**: Page number (0-based)
    - **limit**: Max number of results to return
    - **sort_by**: Field to sort by (name, order, category, etc.)
    - **sort_dir**: Sort direction (asc/desc)
    - **question_group_id**: Filter by question group ID
    - **name**: Filter by name (partial match)
    - **label**: Filter by label (partial match)
    - **category**: Filter by category (partial match)
    - **subcategory**: Filter by subcategory (partial match)
    - **form_field_type**: Filter by form field type
    - **answer_data_type**: Filter by answer data type
    - **is_required**: Filter by required status
    - **is_active**: Filter by active status
    """
    
    # Create the form object with the request parameters
    form = ListQuestionsForm(
        question_group_id=question_group_id,
        name=name,
        label=label,
        category=category,
        subcategory=subcategory,
        form_field_type=form_field_type,
        answer_data_type=answer_data_type,
        is_required=is_required,
        is_active=is_active,
        pagination={
            "page": page,
            "limit": limit,
            "sort_by": sort_by,
            "sort_dir": sort_dir
        }
    )
    
    return await list_questions_handler(form, db)


@manage_site_org_questions_router.put("/update/{question_id}", summary="Update Question")
async def update_question(
    update_data: UpdateQuestionForm,
    question_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Update a question's information
    
    - **question_id**: Question ID to update
    - **question_group_id**: Optional question group ID to update
    - **name**: Optional name to update
    - **label**: Optional label to update
    - **order**: Optional order to update
    - **category**: Optional category to update
    - **subcategory**: Optional subcategory to update
    - **form_field_type**: Optional form field type to update
    - **answer_data_type**: Optional answer data type to update
    - **is_required**: Optional required status to update
    - **is_active**: Optional active status to update
    """
    update_data.question_id = question_id
    
    return await update_question_handler(update_data, db)


@manage_site_org_questions_router.delete("/delete/{question_id}", summary="Delete Question")
async def delete_question(
    question_id: int,
    user_context: KitsaAdminContext,  # Write access for manage routes
    db: DBSession
) -> StandardResponse:
    """
    Delete a question by its ID
    
    - **question_id**: Question ID to delete
    """
    
    # Create the form object with the request parameters
    form = DeleteQuestionForm(
        question_id=question_id
    )
    
    return await delete_question_handler(form, db)

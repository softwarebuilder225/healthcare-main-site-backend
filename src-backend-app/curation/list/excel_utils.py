import io
import logging
from datetime import datetime
from typing import List, Dict, Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)


def create_sites_excel_response(masters_data: List[Dict[str, Any]], filename_prefix: str = "site_curation_data") -> StreamingResponse:
    """
    Create a beautifully formatted Excel file from site curation data and return as StreamingResponse.
    
    Args:
        masters_data: List of site curation dictionaries
        filename_prefix: Prefix for the generated filename
        
    Returns:
        StreamingResponse: Excel file ready for download
    """
    try:
        # Create Excel file
        excel_data = _create_excel_file(masters_data)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{filename_prefix}_{timestamp}.xlsx"
        
        # Return Excel file as StreamingResponse
        return StreamingResponse(
            io.BytesIO(excel_data),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
        
    except Exception as e:
        logger.error(f"Error creating Excel response: {str(e)}")
        raise


def _create_excel_file(masters_data: List[Dict[str, Any]]) -> bytes:
    """
    Create a nicely formatted Excel file from the masters data.
    
    Args:
        masters_data: List of site curation dictionaries
        
    Returns:
        bytes: Excel file content as bytes
    """
    # Create workbook and worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Site Curation Data"
    
    # Define headers with user-friendly names
    # MERGE OPERATION COLUMNS FIRST - for merge operations workflow
    headers = [
        ("merge", "merge"),           # Empty column for users to fill - indicates sites to merge
        ("group", "group"),           # Empty column for users to fill - group ID for merge
        ("parent", "parent"),         # Empty column for users to fill - which site is the parent
        ("child", "child"),           # Empty column for users to fill - which sites are children
        
        # EXISTING DATA COLUMNS
        ("ID", "id"),
        ("Kitsa ID", "kitsa_id"), 
        ("Profile ID", "profile_id"),
        ("Site Name", "site_name"),
        ("Current Name", "current_name"),
        ("Action Type", "action_type"),
        ("Site ID", "site_id"),
        ("Organization Type", "organization_type"),
        ("Is Verified", "is_verified"),
        ("Is Active", "is_active"),
        ("Is EHR Connected", "is_ehr_connected"),
        ("Is Parent", "is_parent"),
        ("Profile Completion", "profile_completion"),
        ("Address", "address"),
        ("Address 2", "address2"),
        ("City", "city"),
        ("State", "state"),
        ("ZIP", "zip"),
        ("Country", "country"),
        ("Latitude", "latitude"),
        ("Longitude", "longitude"),
        ("Tags", "tags"),
        ("Notes", "notes"),
        ("Organizations", "organizations"),
        ("Created At", "created_at"),
        ("Updated At", "updated_at"),
        ("CTGov Name", "ctgov_name"),
        ("CTGov City", "ctgov_city"),
        ("CTGov State", "ctgov_state"),
        ("CTGov ZIP", "ctgov_zip"),
        ("CTGov Country", "ctgov_country"),
        ("Alternate Name", "alternate_name"),
        ("Is Primary", "is_primary"),
        ("Google Place ID", "google_place_id"),
    ]
    
    # Add headers to first row
    _add_headers(ws, headers)
    
    # Add data rows
    _add_data_rows(ws, masters_data, headers)
    
    # Format worksheet
    _format_worksheet(ws, headers)
    
    # Save to bytes
    excel_buffer = io.BytesIO()
    wb.save(excel_buffer)
    excel_buffer.seek(0)
    
    return excel_buffer.getvalue()


def _add_headers(ws, headers):
    """Add styled headers to the worksheet."""
    for col_idx, (header_name, _) in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header_name)
        # Style headers: bold, blue background, white text
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _add_data_rows(ws, masters_data, headers):
    """Add formatted data rows to the worksheet."""
    for row_idx, master in enumerate(masters_data, 2):  # Start from row 2 (after headers)
        for col_idx, (_, field_key) in enumerate(headers, 1):
            # Handle the merge operation columns (they should be empty for user input)
            if field_key in ["merge", "group", "parent", "child"]:
                value = ""  # Leave empty for user to fill in
            else:
                # Get value from data
                value = master.get(field_key, "")
            
            # Format the value
            formatted_value = _format_cell_value(field_key, value)
            
            # Add to worksheet
            cell = ws.cell(row=row_idx, column=col_idx, value=formatted_value)
            
            # Style alternating rows
            if row_idx % 2 == 0:
                cell.fill = PatternFill(start_color="F8F9FA", end_color="F8F9FA", fill_type="solid")
                
            # Special styling for merge operation columns
            if field_key in ["merge", "group", "parent", "child"]:
                cell.fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")  # Light yellow background
                cell.font = Font(italic=True, color="856404")  # Dark yellow text
                
            # Center align certain columns
            if field_key in ["id", "site_id", "is_verified", "is_active", "is_ehr_connected", "is_parent", "merge", "group", "parent", "child"]:
                cell.alignment = Alignment(horizontal="center", vertical="center")


def _format_cell_value(field_key: str, value: Any) -> str:
    """Format cell value based on field type."""
    if field_key == "tags" and isinstance(value, list):
        return ", ".join(value) if value else ""
    elif field_key == "organizations" and isinstance(value, list):
        return ", ".join([org.get("org_name", "") for org in value]) if value else ""
    elif field_key in ["is_verified", "is_active", "is_ehr_connected", "is_parent", "is_primary"]:
        return "Yes" if value else "No" if value is not None else ""
    elif field_key in ["profile_completion", "latitude", "longitude"]:
        return str(value) if value is not None else ""
    elif field_key in ["created_at", "updated_at"]:
        # Format dates nicely
        if value:
            try:
                # If it's already formatted as ISO string, parse and reformat
                dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return dt.strftime("%Y-%m-%d %H:%M:%S")
            except:
                return str(value)  # Keep original value if parsing fails
        return ""
    else:
        return str(value) if value is not None else ""


def _format_worksheet(ws, headers):
    """Apply formatting to the entire worksheet."""
    # Auto-adjust column widths and set maximum width
    for col_idx, (header_name, _) in enumerate(headers, 1):
        column_letter = get_column_letter(col_idx)
        
        # Calculate optimal width based on content
        max_length = len(header_name)
        for row in ws[f'{column_letter}2:{column_letter}{ws.max_row}']:
            for cell in row:
                try:
                    cell_length = len(str(cell.value))
                    if cell_length > max_length:
                        max_length = cell_length
                except:
                    pass
        
        # Set width with reasonable limits
        adjusted_width = min(max(max_length + 2, 10), 50)  # Min 10, Max 50
        ws.column_dimensions[column_letter].width = adjusted_width
    
    # Freeze the top row (headers)
    ws.freeze_panes = "A2"
    
    # Add auto-filter to headers
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"
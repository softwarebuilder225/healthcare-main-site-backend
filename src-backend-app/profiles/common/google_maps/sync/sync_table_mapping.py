"""
Mapping configuration for syncing Google Maps data to site tables.
This file defines which Google Maps fields map to which database table columns.
"""

# SITE CONTACT TABLE MAPPING
SITE_CONTACT_MAPPING = {
    # Database column: List of possible Google Maps field names
    'website_url'               : ['website'],
    'phone'                     : ['phone_number'],
    'email'                     : ['emails_and_contacts.emails'],
    'primary_contact_info'      : [],
    'secondary_contact_info'    : []
}


# SITE LOCATION TABLE MAPPING
SITE_LOCATION_MAPPING = {
    # Database column: List of possible Google Maps field names
    'name'                      : ['name'],
    'alternate_name'            : ['alternate_name', 'alt_name'],
    'address'                   : ['full_address',],
    'address2'                  : ['address_line_2', 'address2'],
    'city'                      : ['city'],
    'state'                     : ['state'],
    'zip'                       : ['zip_code', 'zipcode'],
    'country'                   : ['country'],
    'latitude'                  : ['latitude'],
    'longitude'                 : ['longitude'],
    'google_place_id'           : ['place_id']
}


# SITE MEDIA TABLE MAPPING
SITE_MEDIA_MAPPING = {
    # Array fields containing photo data (field names in Google Maps table that contain arrays)
    'photo_arrays': [
        'photos_sample'           # Primary field name for photos array
    ],
    
    # For individual photo objects - mapping properties to SiteMedia columns
    'media_type': ['type'],
    'title': [],
    'description': [],
    'url': ['photo_url_large', 'photo_url'],
    'source': [],
    'source_url': [],
    'latitude': ['latitude'],
    'longitude': ['longitude'],
    'source_timestamp': ['photo_timestamp'],
    
    # Metadata fields 
    'file_metadata': {
        'photo_id': ['photo_id'],
    }
}

# SITE DATA ANSWER REGISTRY MAPPING
SITE_DATA_ANSWER_REGISTRY_MAPPING = {
    # Database column: List of possible Google Maps field names
    'amenities_available' : [
        "about.details.Amenities.Restroom",
        "about.details.Amenities.Gender-neutral restroom",
        "about.details.Children.Nursing room"
    ],
    'accessibility_features' : [
        "about.details.Accessibility.Wheelchair accessible entrance",
        "about.details.Accessibility.Wheelchair accessible parking lot",
        "about.details.Accessibility.Wheelchair accessible restroom",
        "about.details.Accessibility.Assistive hearing loop",
        "about.details.Accessibility.Wheelchair accessible seating"
    ],
    'parking_options' : [
        "about.details.Parking.Paid parking garage", 
        "about.details.Parking.On-site parking"
    ],
    'facebook_page_url' : "emails_and_contacts.facebook",
    'instagram_profile_url' : "emails_and_contacts.instagram",
    'yelp_business_page_url' : "emails_and_contacts.yelp",
    'tiktok_profile_url' : "emails_and_contacts.tiktok",
    'snapchat_profile_url' : "emails_and_contacts.snapchat",
    'twitter_profile_url' : "emails_and_contacts.twitter",
    'linkedIn_page_url' : "emails_and_contacts.linkedin",
    'gitHub_profile_url' : "emails_and_contacts.github",
    'youtube_channel_url' : "emails_and_contacts.youtube",
    'pinterest_profile_url' : "emails_and_contacts.pinterest"
}

# ANSWER REGISTRY BOOLEAN TO VALUE MAPPING
BOOLEAN_TO_VALUE_MAPPING = {
    'about.details.Amenities.Restroom': 'restroom',
    'about.details.Amenities.Gender-neutral restroom': 'gender_neutral_restroom',
    'about.details.Children.Nursing room': 'nursing_room',
    'about.details.Accessibility.Wheelchair accessible entrance': 'wheelchair_accessible_entrance',
    'about.details.Accessibility.Wheelchair accessible parking lot': 'wheelchair_accessible_parking_lot',
    'about.details.Accessibility.Wheelchair accessible restroom': 'wheelchair_accessible_restroom',
    'about.details.Accessibility.Assistive hearing loop': 'assistive_hearing_loop',
    'about.details.Accessibility.Wheelchair accessible seating': 'wheelchair_accessible_seating',
    'about.details.Parking.Paid parking garage': 'paid_parking_garage',
    'about.details.Parking.On-site parking': 'on_site_parking'
}


# ============================================================================
# FIELD CATEGORIES AND PRIORITIES
# ============================================================================

# Fields that should be treated as required (fallback to default if missing)
REQUIRED_FIELDS = {
    'KitsaSiteNameLocation': ['name', 'site_id'],
    'KitsaSiteContact': ['site_id'],
    'SiteMedia': ['site_id', 'url', 'media_type']
}

# Fields that should be skipped if null/empty
SKIP_IF_EMPTY = [
    'alternate_name',
    'address2',
    'primary_contact_info',
    'secondary_contact_info',
    'thumbnail_url',
    'medium_url',
    'description',
    'title'
]

# Numeric fields that need type conversion
NUMERIC_FIELDS = {
    'latitude': 'Decimal',
    'longitude': 'Decimal',
    'media_order': 'Integer'
}

# Boolean fields
BOOLEAN_FIELDS = [
    'is_primary',
    'is_active'
]

# Date/DateTime fields
DATETIME_FIELDS = [
    'source_timestamp',
    'source_updated_at',
    'photo_datetime_utc'
]

# JSONB fields
JSONB_FIELDS = [
    'primary_contact_info',
    'secondary_contact_info',
    'file_metadata'
]


# ============================================================================
# MAPPING PRIORITY RULES
# ============================================================================

"""
When multiple Google Maps fields could map to the same database column:
1. Use the first non-null value from the priority list
2. If all are null, skip the field (unless it's required)
3. For required fields, use a default value or raise an error

Example:
    For 'phone' column, check fields in order:
    1. 'phone'
    2. 'phone_number'
    3. 'phoneNumber'
    Use the first one that has a value.
"""

# Default values for required fields when no data is available
DEFAULT_VALUES = {
    'is_primary': False,
    'is_active': True,
    'source': 'Google Maps',
    'media_order': 0
}

# ============================================================================
# VALIDATION RULES
# ============================================================================

VALIDATION_RULES = {
    'email': {
        'regex': r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$',
        'error_message': 'Invalid email format'
    },
    'phone': {
        'regex': r'^\+?[\d\s\-\(\)\.]{10,}$',
        'error_message': 'Invalid phone format'
    },
    'url': {
        'regex': r'^https?://.+',
        'error_message': 'URL must start with http:// or https://'
    },
    'zip': {
        'regex': r'^\d{5}(-\d{4})?$',  # US format
        'error_message': 'Invalid ZIP code format'
    }
}


# ============================================================================
# HELPER FUNCTION TO GET FIELD VALUE
# ============================================================================

def get_mapped_value(data: dict, field_list: list, default=None):
    """
    Get the first non-null value from a list of possible field names.
    
    Args:
        data: Dictionary containing the data
        field_list: List of field names to check (in priority order)
        default: Default value if no field has data
        
    Returns:
        The first non-null value found, or default
    """
    for field_name in field_list:
        value = data.get(field_name)
        
        if value is not None and value != '':
            return value
    
    return default


def get_nested_value(data: dict, field_path: str):
    """
    Get value from nested dict using dot notation.
    
    Args:
        data: Dictionary to search
        field_path: Dot-separated path (e.g., 'location.lat')
        
    Returns:
        Value at the path, or None if not found
    """
    keys = field_path.split('.')
    value = data
    try:
        for key in keys:
            value = value[key]
        return value
    except (KeyError, TypeError):
        return None
    
def get_mapped_value_list(data: dict, field_list: list, default=None):
    """
    Get the list of non-null values from a list of possible field names.
    
    Args:
        data: Dictionary containing the data
        field_list: List of field names to check (in priority order)
        default: Default value if no field has data
        
    Returns:
        list of values found, or default
    """
    values = []

    for field_name in field_list:
        value = data.get(field_name)
        
        if value is not None and value != '':
            if isinstance(value, bool):
                # Map boolean to specific value if defined
                mapped_value = BOOLEAN_TO_VALUE_MAPPING.get(field_name)
                if mapped_value:
                    values.append(mapped_value)
            else:
                values.append(value)

    return values if values else default
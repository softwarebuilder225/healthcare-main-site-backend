GOOGLE_MAPS_QA_MAPPING = {
  "schema_version": "3.0",
  "source_type": "google_maps",
  "description": "Complete Google Maps attribute extraction schema with question groups",
  
  "question_groups": {
    "basic_business_info": {
      "name": "basic_business_info",
      "label": "Basic Business Information",
      "order": 1,
      "is_public": True,
      "description": "Core business identification and classification data"
    },
    "location_details": {
      "name": "location_details", 
      "label": "Location & Address Details",
      "order": 2,
      "is_public": True,
      "description": "Geographic location and address information"
    },
    "contact_social": {
      "name": "contact_social",
      "label": "Contact & Social Media",
      "order": 3,
      "is_public": True,
      "description": "Contact information and social media presence"
    },
    "ratings_reviews": {
      "name": "ratings_reviews",
      "label": "Ratings & Reviews",
      "order": 4,
      "is_public": True,
      "description": "Customer feedback, ratings, and review data"
    },
    "business_features": {
      "name": "business_features",
      "label": "Business Features & Amenities",
      "order": 5,
      "is_public": False,
      "description": "Accessibility, services, amenities, and operational features"
    },
    "operational_info": {
      "name": "operational_info",
      "label": "Operational Information",
      "order": 6,
      "is_public": True,
      "description": "Business hours, scheduling, and operational details"
    }
  },
  
  "extraction_rules": {
    "skip_meta_fields": ["status", "request_id", "parameters"],
    "max_array_items": 10,
    "include_empty_values": False,
    "auto_discover_fields": True,
    "flatten_nested_objects": True,
    "array_handling": "serialize_as_json"
  },
  
  "category_mappings": {
    "basic_info": {
      "question_group": "basic_business_info",
      "category": "Basic Information", 
      "fields": [
        "name", "phone_number", "website", "business_status", "verified", 
        "tld", "timezone", "type", "subtypes", 
        "subtype_gcids", "price_level"
      ]
    },
    "location": {
      "question_group": "location_details",
      "category": "Location",
      "fields": [
        "latitude", "longitude", "full_address", "address", 
        "street_address", "city", "state", "zipcode", "country", "district"
      ]
    },
    "location_details": {
      "question_group": "location_details",
      "category": "Location",
      "subcategory": "Additional Details",
      "fields": [
        "located_in.google_id", "located_in.name"
      ]
    },
    "ratings_reviews": {
      "question_group": "ratings_reviews",
      "category": "Ratings & Reviews",
      "fields": [
        "rating", 
        "review_count",
        "reviews_per_rating",
        "keywords_mentioned_in_reviews"
      ]
    },
    "individual_ratings": {
      "question_group": "ratings_reviews",
      "category": "Ratings & Reviews",
      "subcategory": "Rating Distribution",
      "fields": [
        "reviews_per_rating.1",
        "reviews_per_rating.2",
        "reviews_per_rating.3",
        "reviews_per_rating.4",
        "reviews_per_rating.5"
      ]
    },
    "media": {
      "question_group": "ratings_reviews",
      "category": "Media",
      "fields": [
        "photo_count", "photos_sample"
      ]
    },
    "business_hours": {
      "question_group": "operational_info",
      "category": "Operating Hours",
      "fields": [
        "opening_status",
        "working_hours.Monday",
        "working_hours.Tuesday", 
        "working_hours.Wednesday",
        "working_hours.Thursday",
        "working_hours.Friday",
        "working_hours.Saturday",
        "working_hours.Sunday"
      ]
    },
    "accessibility": {
      "question_group": "business_features",
      "category": "Accessibility",
      "subcategory": "Features",
      "fields": [
        "about.details.Accessibility.Wheelchair accessible entrance",
        "about.details.Accessibility.Wheelchair accessible parking lot",
        "about.details.Accessibility.Wheelchair accessible restroom",
        "about.details.Accessibility.Assistive hearing loop",
        "about.details.Accessibility.Wheelchair accessible seating"
      ]
    },
    "service_options": {
      "question_group": "business_features",
      "category": "Services",
      "subcategory": "Options",
      "fields": [
        "about.details.Service options.Onsite services"
      ]
    },
    "payments": {
      "question_group": "business_features",
      "category": "Payment Methods",
      "fields": [
        "about.details.Payments.Credit cards",
        "about.details.Payments.Debit cards", 
        "about.details.Payments.NFC mobile payments"
      ]
    },
    "crowd_demographics": {
      "question_group": "business_features",
      "category": "Demographics",
      "subcategory": "Crowd",
      "fields": [
        "about.details.Crowd.LGBTQ+ friendly",
        "about.details.Crowd.Transgender safespace"
      ]
    },
    "business_attributes": {
      "question_group": "basic_business_info",
      "category": "Business Attributes",
      "subcategory": "From Business",
      "fields": [
        "about.details.From the business.Identifies as veteran-owned"
      ]
    },
    "business_links": {
      "question_group": "contact_social",
      "category": "External Links",
      "fields": [
        "place_link", "reviews_link", "owner_link", "booking_link", 
        "reservations_link", "order_link"
      ]
    },
    "owner_info": {
      "question_group": "basic_business_info",
      "category": "Business Owner",
      "fields": [
        "owner_id", "owner_name"
      ]
    },
    "google_identifiers": {
      "question_group": "basic_business_info",
      "category": "Google Data",
      "subcategory": "Identifiers",
      "fields": [
        "place_id", "google_mid", "google_id", "cid", "business_id"
      ]
    },
    "directory": {
      "question_group": "basic_business_info",
      "category": "Related Businesses",
      "fields": [
        "directory"
      ]
    },
    "contact_social": {
      "question_group": "contact_social",
      "category": "Contact & Social",
      "fields": [
        "emails_and_contacts.emails",
        "emails_and_contacts.phone_numbers", 
        "emails_and_contacts.facebook",
        "emails_and_contacts.instagram",
        "emails_and_contacts.yelp",
        "emails_and_contacts.tiktok",
        "emails_and_contacts.snapchat",
        "emails_and_contacts.twitter",
        "emails_and_contacts.linkedin",
        "emails_and_contacts.github",
        "emails_and_contacts.youtube",
        "emails_and_contacts.pinterest"
      ]
    },
    "about_summary": {
      "question_group": "basic_business_info",
      "category": "Business Information",
      "subcategory": "Summary",
      "fields": [
        "about.summary"
      ]
    },
    "amenities": {
      "question_group": "business_features",
      "category": "Amenities",
      "fields": [
        "about.details.Amenities.Restroom",
        "about.details.Amenities.Gender-neutral restroom"
      ]
    },
    "planning": {
      "question_group": "operational_info",
      "category": "Planning", 
      "fields": [
        "about.details.Planning.Appointments recommended",
        "about.details.Planning.Appointment required"
      ]
    },
    "parking": {
      "question_group": "business_features",
      "category": "Parking",
      "fields": [
        "about.details.Parking.Paid parking garage", 
        "about.details.Parking.On-site parking"
      ]
    },
    "children_services": {
      "question_group": "business_features",
      "category": "Children Services",
      "fields": [
        "about.details.Children.Nursing room"
      ]
    },
    "additional_service_options": {
      "question_group": "business_features",
      "category": "Services",
      "subcategory": "Additional Options", 
      "fields": [
        "about.details.Service options.Language assistance"
      ]
    },
    "additional_payments": {
      "question_group": "business_features",
      "category": "Payment Methods",
      "subcategory": "Special Programs",
      "fields": [
        "about.details.Payments.Offers free or low-cost care based on individual circumstances"
      ]
    }
  },
  
  "data_type_patterns": {
    "phone": ["phone_number", "emails_and_contacts.phone_numbers"],
    "url": [
      "website", "place_link", "reviews_link", "owner_link", "booking_link", 
      "reservations_link", "order_link", "emails_and_contacts.facebook",
      "emails_and_contacts.instagram", "emails_and_contacts.yelp",
      "emails_and_contacts.tiktok", "emails_and_contacts.snapchat",
      "emails_and_contacts.twitter", "emails_and_contacts.linkedin",
      "emails_and_contacts.github", "emails_and_contacts.youtube",
      "emails_and_contacts.pinterest"
    ],
    "email": ["emails_and_contacts.emails"],
    "boolean": [
      "verified", "about.details.Accessibility.Wheelchair accessible entrance",
      "about.details.Accessibility.Wheelchair accessible parking lot",
      "about.details.Accessibility.Wheelchair accessible restroom",
      "about.details.Accessibility.Assistive hearing loop",
      "about.details.Accessibility.Wheelchair accessible seating",
      "about.details.Service options.Onsite services",
      "about.details.Payments.Credit cards",
      "about.details.Payments.Debit cards",
      "about.details.Payments.NFC mobile payments",
      "about.details.Crowd.LGBTQ+ friendly",
      "about.details.Crowd.Transgender safespace",
      "about.details.From the business.Identifies as veteran-owned",
      "about.details.Amenities.Restroom",
      "about.details.Amenities.Gender-neutral restroom", 
      "about.details.Planning.Appointments recommended",
      "about.details.Planning.Appointment required",
      "about.details.Parking.Paid parking garage",
      "about.details.Parking.On-site parking", 
      "about.details.Children.Nursing room",
      "about.details.Service options.Language assistance",
      "about.details.Payments.Offers free or low-cost care based on individual circumstances"
    ],
    "number": [
      "latitude", "longitude", "rating", "review_count", "photo_count",
      "reviews_per_rating.1", "reviews_per_rating.2", "reviews_per_rating.3",
      "reviews_per_rating.4", "reviews_per_rating.5"
    ],
    "array": [
      "subtypes", "subtype_gcids", "photos_sample", "keywords_mentioned_in_reviews", 
      "directory", "emails_and_contacts.emails", "emails_and_contacts.phone_numbers", 
      "working_hours.Monday", "working_hours.Tuesday", "working_hours.Wednesday",
      "working_hours.Thursday", "working_hours.Friday", "working_hours.Saturday",
      "working_hours.Sunday"
    ],
    "json": [
      "reviews_per_rating",
      "about", "emails_and_contacts",
      "photos_sample", "keywords_mentioned_in_reviews", "directory", "located_in"
    ],
    "text": [
      "name", "business_status", "type", "full_address", "address", 
      "street_address", "city", "state", "zipcode", "country", "timezone", 
      "opening_status", "tld", "district", "price_level", "owner_name", 
      "place_id", "google_mid", "about.summary", "located_in.google_id", 
      "located_in.name"
    ]
  },
  
  "excluded_fields": [
    "status",
    "request_id", 
    "parameters"
  ],
  
  "field_descriptions": {
    "name": "Business name",
    "phone_number": "Primary phone number",
    "website": "Business website URL",
    "business_status": "Current business operational status",
    "verified": "Google verified business status",
    "latitude": "Geographic latitude coordinate",
    "longitude": "Geographic longitude coordinate", 
    "full_address": "Complete formatted address",
    "address": "Street address",
    "street_address": "Street number and name",
    "city": "City name",
    "state": "State or province",
    "zipcode": "ZIP or postal code",
    "country": "Country code",
    "rating": "Google Maps rating (1-5 stars)",
    "review_count": "Total number of reviews",
    "timezone": "Time zone identifier",
    "opening_status": "Current open/closed status",
    "working_hours": "Weekly operating hours schedule",
    "working_hours.Monday": "Monday operating hours",
    "working_hours.Tuesday": "Tuesday operating hours", 
    "working_hours.Wednesday": "Wednesday operating hours",
    "working_hours.Thursday": "Thursday operating hours",
    "working_hours.Friday": "Friday operating hours",
    "working_hours.Saturday": "Saturday operating hours",
    "working_hours.Sunday": "Sunday operating hours",
    "type": "Primary business category",
    "subtypes": "Additional business categories",
    "subtype_gcids": "Google category identifiers",
    "photo_count": "Number of photos available",
    "photos_sample": "Sample photos and details",
    "reviews_per_rating": "Distribution of ratings (1-5 stars)",
    "reviews_per_rating.1": "Number of 1-star reviews",
    "reviews_per_rating.2": "Number of 2-star reviews",
    "reviews_per_rating.3": "Number of 3-star reviews",
    "reviews_per_rating.4": "Number of 4-star reviews",
    "reviews_per_rating.5": "Number of 5-star reviews",
    "keywords_mentioned_in_reviews": "Frequently mentioned keywords in reviews",
    "place_id": "Google Places API identifier",
    "google_id": "Google business ID",
    "cid": "Google business category ID",
    "business_id": "Google business ID",
    "google_mid": "Google Knowledge Graph machine ID",
    "tld": "Top-level domain of website",
    "booking_link": "Online booking URL",
    "reservations_link": "Reservations URL", 
    "order_link": "Online ordering URL",
    "price_level": "Price range indicator",
    "district": "District or neighborhood",
    "owner_name": "Business owner name",
    "owner_id": "Google business owner identifier",
    "directory": "Related nearby businesses",
    "located_in.google_id": "Google ID of containing location",
    "located_in.name": "Name of containing location (building/plaza)",
    "emails_and_contacts": "Contact information and social media",
    "emails_and_contacts.emails": "Email addresses",
    "emails_and_contacts.phone_numbers": "Phone numbers",
    "emails_and_contacts.facebook": "Facebook page URL",
    "emails_and_contacts.instagram": "Instagram profile URL",
    "emails_and_contacts.yelp": "Yelp business page URL",
    "emails_and_contacts.tiktok": "TikTok profile URL",
    "emails_and_contacts.snapchat": "Snapchat profile URL",
    "emails_and_contacts.twitter": "Twitter profile URL",
    "emails_and_contacts.linkedin": "LinkedIn company page URL",
    "emails_and_contacts.github": "GitHub profile URL",
    "emails_and_contacts.youtube": "YouTube channel URL",
    "emails_and_contacts.pinterest": "Pinterest profile URL",
    "about.summary": "Business summary description",
    "about.details.Accessibility.Wheelchair accessible entrance": "Has wheelchair accessible entrance",
    "about.details.Accessibility.Wheelchair accessible parking lot": "Has wheelchair accessible parking",
    "about.details.Accessibility.Wheelchair accessible restroom": "Has wheelchair accessible restroom",
    "about.details.Accessibility.Assistive hearing loop": "Has assistive hearing loop",
    "about.details.Accessibility.Wheelchair accessible seating": "Has wheelchair accessible seating",
    "about.details.Service options.Onsite services": "Provides onsite services",
    "about.details.Payments.Credit cards": "Accepts credit cards",
    "about.details.Payments.Debit cards": "Accepts debit cards", 
    "about.details.Payments.NFC mobile payments": "Accepts NFC mobile payments",
    "about.details.Crowd.LGBTQ+ friendly": "LGBTQ+ friendly establishment",
    "about.details.Crowd.Transgender safespace": "Transgender safe space",
    "about.details.From the business.Identifies as veteran-owned": "Veteran-owned business",
    "about.details.Amenities.Restroom": "Has a restroom",
    "about.details.Amenities.Gender-neutral restroom": "Has a gender-neutral restroom",
    "about.details.Planning.Appointments recommended": "Accepts appointments",
    "about.details.Planning.Appointment required": "Requires appointments",
    "about.details.Parking.Paid parking garage": "Has paid parking",
    "about.details.Parking.On-site parking": "Has on-site parking",
    "about.details.Children.Nursing room": "Has a nursing room",
    "about.details.Service options.Language assistance": "Provides language assistance",
    "about.details.Payments.Offers free or low-cost care based on individual circumstances": "Offers free or low-cost care"
  }
}
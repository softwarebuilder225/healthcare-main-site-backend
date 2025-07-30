from ..base import TestBase


class TestSiteRegistration(TestBase):
    def test_site_registration_create(self):
        """Test creating a new site registration request"""
        test_site_data = {
            "site_name": "Memorial Healthcare Research Center",
            "site_address": "123 Medical Drive",
            "site_address2": "Suite 200",
            "site_city": "Boston",
            "site_state": "Massachusetts",
            "site_zip_code": "02101",
            "site_country": "United States",
            "site_latitude": 42.3601,
            "site_longitude": -71.0589,
            "contact_name": "Dr. Jane Smith",
            "contact_email": "jane.smith@memorial.org",
            "contact_phone": "+1-617-555-0123",
            "role": "Research Director",
            "comment": "New research facility focusing on oncology clinical trials"
        }

        # Make the POST request to create site registration
        response = self.client.post("/site/register", json=test_site_data, headers=self.auth_headers)

        # Assert successful creation
        self.assertEqual(response.status_code, 200)

        response_body = response.json()

        # Verify response structure
        self.assertEqual(response_body['status'], 'success')
        self.assertEqual(response_body['message'], 'Site registration request submitted successfully')
        self.assertIsInstance(response_body['data'], dict)

        # Verify the created request data
        request_data = response_body['data']
        self.assertIsInstance(request_data['id'], int)
        self.assertEqual(request_data['site_name'], test_site_data['site_name'])
        self.assertEqual(request_data['site_address'], test_site_data['site_address'])
        self.assertEqual(request_data['site_city'], test_site_data['site_city'])
        self.assertEqual(request_data['site_state'], test_site_data['site_state'])
        self.assertEqual(request_data['site_country'], test_site_data['site_country'])
        self.assertEqual(request_data['contact_name'], test_site_data['contact_name'])
        self.assertEqual(request_data['contact_email'], test_site_data['contact_email'])
        self.assertEqual(request_data['status'], 'new_request')

        # Verify reference number format
        self.assertIsNotNone(request_data['reference_number'])
        self.assertTrue(request_data['reference_number'].startswith('SR-'))

        # Verify timestamps exist
        self.assertIsNotNone(request_data['created_at'])

    def test_site_registration_create_minimal(self):
        """Test creating a site registration with minimal required fields"""
        minimal_site_data = {
            "site_name": "City General Hospital",
            "site_address": "456 Hospital Ave",
            "site_city": "Chicago",
            "site_state": "Illinois",
            "site_zip_code": "60601",
            "site_country": "United States",
            "contact_name": "Dr. Mike Johnson",
            "contact_email": "mike.johnson@citygen.org"
        }

        response = self.client.post("/site/register", json=minimal_site_data, headers=self.auth_headers)

        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        self.assertEqual(response_body['status'], 'success')

        # Verify minimal data was saved correctly
        request_data = response_body['data']
        self.assertEqual(request_data['site_name'], minimal_site_data['site_name'])
        self.assertEqual(request_data['contact_email'], minimal_site_data['contact_email'])
        self.assertEqual(request_data['status'], 'new_request')

    def test_site_registration_create_duplicate_prevention(self):
        """Test duplicate site registration prevention"""
        site_data = {
            "site_name": "Duplicate Test Hospital",
            "site_address": "789 Test Street",
            "site_city": "Denver",
            "site_state": "Colorado", 
            "site_zip_code": "80201",
            "site_country": "United States",
            "contact_name": "Dr. Test User",
            "contact_email": "test@duplicate.org"
        }

        # Create first registration
        response1 = self.client.post("/site/register", json=site_data, headers=self.auth_headers)
        self.assertEqual(response1.status_code, 200)

        # Try to create duplicate registration
        response2 = self.client.post("/site/register", json=site_data, headers=self.auth_headers)

        # Should fail due to duplicate detection
        self.assertEqual(response2.status_code, (409, 500))

    def test_site_registration_create_invalid_data(self):
        """Test error handling with invalid data"""
        invalid_site_data = {
            "site_name": "",  # Empty site name should fail
            "site_address": "123 Test St",
            "site_city": "Test City",
            "site_state": "TS",
            "site_zip_code": "12345",
            "site_country": "Test Country",
            "contact_name": "Test User",
            "contact_email": "invalid-email"  # Invalid email format
        }

        response = self.client.post("/site/register", json=invalid_site_data, headers=self.auth_headers)

        # Should return validation error
        self.assertIn(response.status_code, [400, 422])  # Bad request or validation error

    def test_site_registration_create_invalid_coordinates(self):
        """Test validation of coordinates"""
        invalid_coord_data = {
            "site_name": "Test Hospital",
            "site_address": "123 Test St",
            "site_city": "Test City",
            "site_state": "Test State",
            "site_zip_code": "12345",
            "site_country": "Test Country",
            "contact_name": "Test User",
            "contact_email": "test@example.org",
            "site_latitude": 91.0,  # Invalid latitude (> 90)
            "site_longitude": -181.0  # Invalid longitude (< -180)
        }

        response = self.client.post("/site/register", json=invalid_coord_data, headers=self.auth_headers)
        self.assertIn(response.status_code, [400, 422])

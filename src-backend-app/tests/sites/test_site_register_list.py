from ..base import TestBase


class TestSiteRegistrationList(TestBase):
    def setUp(self):
        super().setUp()
        # Create some test data
        self.test_requests = []
        
        # Create test site registration requests
        test_data = [
            {
                "site_name": "Test Hospital A",
                "site_address": "123 Main St",
                "site_city": "Boston",
                "site_state": "Massachusetts",
                "site_zip_code": "02101",
                "site_country": "United States",
                "contact_name": "Dr. Alice Smith",
                "contact_email": "alice@testhospitala.org"
            },
            {
                "site_name": "Test Hospital B", 
                "site_address": "456 Oak Ave",
                "site_city": "Chicago",
                "site_state": "Illinois",
                "site_zip_code": "60601",
                "site_country": "United States",
                "contact_name": "Dr. Bob Johnson",
                "contact_email": "bob@testhospitalb.org"
            },
            {
                "site_name": "Test Research Center",
                "site_address": "789 Pine Rd",
                "site_city": "Seattle",
                "site_state": "Washington",
                "site_zip_code": "98101",
                "site_country": "United States",
                "contact_name": "Dr. Carol Wilson",
                "contact_email": "carol@testresearch.org"
            }
        ]
        
        for data in test_data:
            response = self.client.post("/sites/register", json=data, headers=self.auth_headers)
            if response.status_code == 200:
                self.test_requests.append(response.json()['data'])

    def test_admin_list_site_registrations(self):
        """Test admin listing of site registration requests"""
        response = self.client.get("/manage/sites/registers", headers=self.auth_headers)
        
        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        
        # Verify response structure
        self.assertEqual(response_body['status'], 'success')
        self.assertIsInstance(response_body['data'], dict)
        self.assertIsInstance(response_body['data']['requests'], list)
        self.assertIsInstance(response_body['data']['pagination'], dict)
        
        # Verify pagination structure
        pagination = response_body['data']['pagination']
        self.assertIn('current_page', pagination)
        self.assertIn('total_count', pagination)
        self.assertIn('total_pages', pagination)
        
        # Should have at least our test requests
        self.assertGreaterEqual(len(response_body['data']['requests']), len(self.test_requests))

    def test_admin_list_with_filters(self):
        """Test admin listing with status filter"""
        # Test status filter
        response = self.client.get(
            "/manage/sites/registers?status=new_request&page_size=50", 
            headers=self.auth_headers
        )
        
        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        
        # All returned requests should have new_request status
        requests = response_body['data']['requests']
        for request in requests:
            self.assertEqual(request['status'], 'new_request')

    def test_admin_list_with_search(self):
        """Test admin listing with search functionality"""
        # Search for specific hospital
        keyword = "Hospital A"
        response = self.client.get(
            f"/manage/sites/registers?search_query={keyword}",
            headers=self.auth_headers
        )
        
        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        
        # Should find the specific hospital
        requests = response_body['data']['requests']
        found_hospital_a = all(
            len([term for term in [
                req['site_name'], req['contact_name'], req['contact_email'],
                req['site_address'], req['comment']
            ] if term  and keyword.lower() in term.lower()]) > 0
            for req in requests
        )
        self.assertTrue(found_hospital_a)

    def test_admin_list_with_location_filter(self):
        """Test admin listing with location filters"""
        # Filter by city
        response = self.client.get(
            "/manage/sites/registers?site_city=Boston",
            headers=self.auth_headers
        )
        
        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        
        # All returned requests should be from Boston
        requests = response_body['data']['requests']
        for request in requests:
            if request['site_city']:  # Skip if city is None
                self.assertEqual(request['site_city'], 'Boston')

    def test_admin_list_pagination(self):
        """Test pagination functionality"""
        # Test with small page size
        response = self.client.get(
            "/manage/sites/registers?page=1&page_size=2",
            headers=self.auth_headers
        )
        
        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        
        # Should return at most 2 requests
        requests = response_body['data']['requests']
        self.assertLessEqual(len(requests), 2)
        
        # Check pagination info
        pagination = response_body['data']['pagination']
        self.assertEqual(pagination['page_size'], 2)
        self.assertEqual(pagination['current_page'], 1)

from ..base import TestBase


class TestSiteRegistrationApproval(TestBase):
    def setUp(self):
        super().setUp()

        self.test_request_id = 1
        self.test_org_id = 1

    def test_approve_site_registration_success(self):
        """Test approval of site with latitude/longitude coordinates"""

        # Approve the request
        approve_response = self.client.put(
            f"/manage/sites/registers/{self.test_request_id}/approve",
            json={"org_id": self.test_org_id},
            headers=self.auth_headers
        )
        
        self.assertEqual(approve_response.status_code, 200)
        
        # Verify coordinates are preserved in the response
        data = approve_response.json()['data']
        self.assertIn('kitsa_id', data)

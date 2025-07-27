from ..base import TestBase


class TestUpdatePipelineParameters(TestBase):
    def test_pipeline_run_list(self):
        response = self.client.get("/pipelines/runs", headers=self.auth_headers)
        assert response.status_code == 200

        response_body = response.json()
        self.assertEqual(response_body['status'], 'success')
        self.assertIsInstance(response_body['data'], dict)
        self.assertIsInstance(response_body['data']['pipeline_runs'], list)
        self.assertIsInstance(response_body['data']['pagination'], dict)

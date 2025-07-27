from ..base import TestBase


class TestUpdatePipelineParameters(TestBase):
    def test_update_pipeline_parameters_success(self):
        # Replace with valid seeded values from your test DB
        pipeline_id = "test_pipeline_001"
        stage_ids = [7, 8, 9]  # must match valid stage IDs in the DB

        payload = {
            "parameters": [
                {
                    "name": "learning_rate",
                    "description": "Controls the optimizer step size",
                    "param_type": "number",
                    "default": "0.01",
                    "choices": None,
                    "stages": stage_ids
                }
            ]
        }

        response = self.client.put(
            f"/pipelines/definitions/{pipeline_id}/parameters",
            json=payload,
            headers=self.auth_headers
        )

        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["message"], "Updated parameters successfully")
        self.assertIsInstance(data["data"], list)

    def test_run_pipeline_with_parameters(self):
        pipeline_id = "test_pipeline_001"
        stage_ids = [7, 8, 9]  # must match valid stage IDs in the DB

        payload = {
            "stages": stage_ids,
            "parameters": [
                {
                    "parameter_id": 1,
                    "parameter_value": 2
                },
                {
                    "parameter_id": 3,
                    "parameter_value": 1000
                },
                {
                    "parameter_id": 4,
                    "parameter_value": "ihm"
                }
            ],
            "resource_config": {
                "cpu": 1024,
                "memory": 2048
            }
        }

        response = self.client.put(
            f"/pipelines/definitions/{pipeline_id}/run",
            json=payload,
            headers=self.auth_headers
        )

        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["message"], "Pipeline run initiated successfully")
        self.assertIsInstance(data["data"], dict)
        self.assertEqual(data["data"]["pipeline_id"], "test_pipeline_001")
        self.assertIsInstance(data["data"]["stages"], list)

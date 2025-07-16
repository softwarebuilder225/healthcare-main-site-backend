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

        assert response.status_code == 200, response.text
        data = response.json()

        assert data["status"] == "success"
        assert data["message"] == "Updated parameters successfully"
        assert isinstance(data["data"], list)
        assert data["data"][0]["name"] == "learning_rate"
        assert data["data"][0]["param_type"] == "number"
        assert data["data"][0]["stages"] == stage_ids

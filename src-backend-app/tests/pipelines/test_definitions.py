from ..base import TestBase


class TestPipelineDefinition(TestBase):
    def test_definition_list(self):
        response = self.client.get("/pipelines/definitions", headers=self.auth_headers)
        assert response.status_code == 200

        response_body = response.json()
        self.assertEqual(response_body['status'], 'success')
        self.assertIsInstance(response_body['data'], dict)
        self.assertIsInstance(response_body['data']['pipelines'], list)
        self.assertIsInstance(response_body['data']['pagination'], dict)

        # if len(response_body['data']['pipelines']) == 0:
        #     return
        
        # first_pipeline, *_ = response_body['data']['pipelines']

        # retrieve_response = self.client.get(f'/pipelines/definitions/{first_pipeline["pipeline_id"]}', headers=self.auth_headers)
        # self.assertEqual(retrieve_response.status_code, 200)

    def test_pipeline_definition_create(self):
        # Test data for creating a pipeline definition
        test_pipeline_data = {
            "pipeline_id": "test_pipeline_001",
            "pipeline_name": "Test Pipeline Definition",
            "resource_config": {
                "cpu": "2048",
                "memory": "4096"
            },
            "stages": [
                {
                    "stage_id": "stage_001",
                    "stage_name": "Data Extraction",
                    "stage_description": "Extract data from source systems",
                    "display_order": 1,
                    "stage_run_config": {
                        "source_type": "database",
                        "connection_string": "postgresql://localhost:5432/test_db"
                    },
                    "details": {
                        "estimated_runtime": "5 minutes",
                        "dependencies": []
                    },
                    "tags": ["extraction", "database"],
                    "notes": "Initial data extraction stage"
                },
                {
                    "stage_id": "stage_002", 
                    "stage_name": "Data Transformation",
                    "stage_description": "Transform and clean the extracted data",
                    "display_order": 2,
                    "stage_run_config": {
                        "transformation_type": "pandas",
                        "clean_nulls": True
                    },
                    "details": {
                        "estimated_runtime": "10 minutes",
                        "dependencies": ["stage_001"]
                    },
                    "tags": ["transformation", "cleaning"],
                    "notes": "Data cleaning and transformation stage"
                },
                {
                    "stage_id": "stage_003",
                    "stage_name": "Data Loading",
                    "stage_description": "Load transformed data to destination",
                    "display_order": 3,
                    "stage_run_config": {
                        "destination_type": "warehouse",
                        "table_name": "processed_data"
                    },
                    "details": {
                        "estimated_runtime": "3 minutes",
                        "dependencies": ["stage_002"]
                    },
                    "tags": ["loading", "warehouse"],
                    "notes": "Final data loading stage"
                }
            ]
        }

        # Make the POST request to create pipeline definition
        response = self.client.post("/pipelines/definitions", json=test_pipeline_data, headers=self.auth_headers)

        # Assert successful creation
        self.assertEqual(response.status_code, 200)

        response_body = response.json()

        # Verify response structure
        self.assertEqual(response_body['status'], 'success')
        self.assertEqual(response_body['message'], 'Pipeline Definition created successfully')
        self.assertIsInstance(response_body['data'], dict)

        # Verify the created pipeline data
        pipeline_data = response_body['data']
        self.assertIsInstance(pipeline_data['id'], int)
        self.assertEqual(pipeline_data['pipeline_id'], test_pipeline_data['pipeline_id'])
        self.assertEqual(pipeline_data['pipeline_name'], test_pipeline_data['pipeline_name'])
        self.assertEqual(pipeline_data['resource_config'], test_pipeline_data['resource_config'])

        # Verify timestamps exist
        self.assertIsNotNone(pipeline_data['created_at'])
        self.assertIsNotNone(pipeline_data['updated_at'])

        # Verify stages were created
        self.assertIn('stages', pipeline_data)
        self.assertIsInstance(pipeline_data['stages'], list)
        self.assertEqual(len(pipeline_data['stages']), 3)

        # Verify first stage details
        first_stage = pipeline_data['stages'][0]
        self.assertIsInstance(first_stage['id'], int)
        self.assertEqual(first_stage['stage_id'], 'stage_001')
        self.assertEqual(first_stage['stage_name'], 'Data Extraction')
        self.assertEqual(first_stage['display_order'], 1)
        self.assertEqual(first_stage['stage_run_config']['source_type'], 'database')

        # Verify stages are ordered correctly
        stage_orders = [stage['display_order'] for stage in pipeline_data['stages']]
        self.assertEqual(stage_orders, [1, 2, 3])

        # Verify stage IDs match expected values
        stage_ids = [stage['stage_id'] for stage in pipeline_data['stages']]
        expected_stage_ids = ['stage_001', 'stage_002', 'stage_003']
        self.assertEqual(stage_ids, expected_stage_ids)

    def test_pipeline_definition_create_minimal(self):
        """Test creating a pipeline with minimal required fields"""
        minimal_pipeline_data = {
            "pipeline_id": "minimal_pipeline_001",
            "pipeline_name": "Minimal Test Pipeline",
            "resource_config": {"cpu": 1024, "memory": 2048},
            "stages": [
                {
                    "stage_id": "minimal_stage_001",
                    "stage_name": "Minimal Stage",
                    "display_order": 1,
                    "stage_run_config": {"cpu": 1024, "memory": 2048}
                }
            ]
        }

        response = self.client.post("/pipelines/definitions", json=minimal_pipeline_data, headers=self.auth_headers)

        self.assertEqual(response.status_code, 200)
        response_body = response.json()
        self.assertEqual(response_body['status'], 'success')

        # Verify minimal data was saved correctly
        pipeline_data = response_body['data']
        self.assertEqual(pipeline_data['pipeline_id'], minimal_pipeline_data['pipeline_id'])
        self.assertEqual(pipeline_data['pipeline_name'], minimal_pipeline_data['pipeline_name'])
        self.assertEqual(len(pipeline_data['stages']), 1)

    def test_pipeline_definition_create_duplicate_id_update_and_delete(self):
        """Test error handling when creating pipeline with duplicate ID"""
        pipeline_data = {
            "pipeline_id": "duplicate_test_pipeline",
            "pipeline_name": "First Pipeline",
            "resource_config": {"cpu": 1024, "memory": 2048},
            "stages": [
                {
                    "stage_id": "stage_001",
                    "stage_name": "Test Stage",
                    "display_order": 1,
                    "stage_run_config": {"cpu": 1024, "memory": 2048}
                }
            ]
        }

        # Create first pipeline
        response1 = self.client.post("/pipelines/definitions", json=pipeline_data, headers=self.auth_headers)
        self.assertEqual(response1.status_code, 200)

        # Try to create second pipeline with same ID
        pipeline_data["pipeline_name"] = "Second Pipeline"
        response2 = self.client.post("/pipelines/definitions", json=pipeline_data, headers=self.auth_headers)

        # Should fail due to unique constraint
        self.assertEqual(response2.status_code, 500)  # Or appropriate error code

        delete_response = self.client.delete(f'/pipelines/definitions/{response1.json()["data"]["pipeline_id"]}', headers=self.auth_headers)
        self.assertEqual(delete_response.status_code, 200)

    def test_pipeline_definition_create_invalid_data(self):
        """Test error handling with invalid data"""
        invalid_pipeline_data = {
            "pipeline_id": "",  # Empty pipeline_id should fail
            "pipeline_name": "Invalid Pipeline",
            "stages": []  # No stages should fail
        }

        response = self.client.post("/pipelines/definitions", json=invalid_pipeline_data, headers=self.auth_headers)

        # Should return validation error
        self.assertIn(response.status_code, [400, 422])  # Bad request or validation error

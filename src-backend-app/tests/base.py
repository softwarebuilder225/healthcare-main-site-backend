import os
from unittest import TestCase
from fastapi.testclient import TestClient
from main import app


class TestBase(TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.auth_token = os.getenv('TEST_AUTH_TOKEN')
        self.auth_headers = {"Authorization": f"Bearer {self.auth_token}"}

        return super().setUp()

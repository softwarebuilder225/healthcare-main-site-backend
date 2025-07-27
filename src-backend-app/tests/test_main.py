from .base import TestBase


class TestMainApp(TestBase):
    def test_root(self):
        response = self.client.get("/")
        assert response.status_code == 200
        assert response.json() == {"message": "Welcome to Kitsa.com Main Website Backend API"}

    def test_health_check(self):
        response = self.client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

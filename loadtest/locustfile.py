"""Load test for RegisterMe.

Each simulated user mostly reads the user list and sometimes registers.
Registration is CPU-heavy (bcrypt), so it is what drives the HPA to scale.
"""

import uuid

from locust import HttpUser, between, task


class Visitor(HttpUser):
    wait_time = between(0.5, 2)

    @task(3)
    def view_users(self):
        self.client.get("/api/users", name="GET /api/users")

    @task(1)
    def register(self):
        email = f"load-{uuid.uuid4().hex[:12]}@example.com"
        payload = {"name": "Load Tester", "email": email, "password": "loadtest123"}
        with self.client.post("/api/register", json=payload, name="POST /api/register", catch_response=True) as r:
            if r.status_code == 201:
                r.success()
            else:
                r.failure(f"status {r.status_code}")

    @task(1)
    def health(self):
        self.client.get("/health", name="GET /health")

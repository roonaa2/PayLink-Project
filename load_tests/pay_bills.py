"""NFR-3: 100 payments per second for 1 minute against the mock billers.

    locust -f load_tests/pay_bills.py --headless -u 100 -r 100 -t 60s -H http://localhost:8000

Each simulated customer starts one payment per second, so 100 customers ask for 100
payments per second. A payment counts as a success only if it ends COMPLETED.
"""
import uuid

from locust import HttpUser, constant_throughput, task


class Customer(HttpUser):
    wait_time = constant_throughput(1)

    def on_start(self):
        self.customer_id = str(uuid.uuid4())

    @task
    def pay_electricity(self):
        body = {
            "customer_id": self.customer_id,
            "biller_code": "ELECTROCO",
            "account_ref": "METER-1",
            "amount": "100.00",
        }
        headers = {"Idempotency-Key": uuid.uuid4().hex}
        with self.client.post(
            "/payments", json=body, headers=headers, catch_response=True
        ) as response:
            if response.status_code != 200:
                response.failure(f"HTTP {response.status_code}")
            elif response.json()["payment"]["state"] != "COMPLETED":
                response.failure(response.json()["payment"]["state"])

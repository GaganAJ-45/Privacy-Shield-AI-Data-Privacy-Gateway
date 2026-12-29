"""The same token must resolve against only the current request."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.test import Client

from . import PipelineCase, answer

MESSAGES = ("My name is Ravi Kumar.", "My name is Priya Sharma.")
CLEAN = "My name is [PERSON_1]."


class RequestIsolation(PipelineCase):
    def test_independent_clients_and_reused_client(self):
        for client, text in zip((self.client, Client(), self.client), (*MESSAGES, MESSAGES[1])):
            response = client.post("/process/", {"message": text})
            self.check_success(response, CLEAN, {"PERSON": 1}, text)

    def test_failure_does_not_seed_next_mapping(self):
        self.create.side_effect = [answer("[PERSON_2]"), answer(CLEAN), answer("[PERSON_1]")]
        self.assertEqual(self.post(MESSAGES[0]).status_code, 502)
        self.check_success(self.post(MESSAGES[1]), CLEAN, {"PERSON": 1}, MESSAGES[1])
        response = self.post("Please help.")
        self.assertEqual(response.status_code, 502)
        self.assertEqual(set(response.json()), {"error", "restoration_success"})
        self.assertEqual(self.create.call_count, 3)

    def test_overlapping_requests(self):
        ready = Barrier(2, timeout=20)

        def synchronized_reply(**request):
            ready.wait()  # Both mappings exist before either restoration starts.
            return answer(request["input"])

        def submit(text):
            return Client().post("/process/", {"message": text})

        self.create.side_effect = synchronized_reply
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(submit, MESSAGES))
        self.assertEqual(self.create.call_count, 2)
        for index, (text, response) in enumerate(zip(MESSAGES, responses)):
            self.check_request(CLEAN, index=index)
            self.check_success(response, CLEAN, {"PERSON": 1}, text)

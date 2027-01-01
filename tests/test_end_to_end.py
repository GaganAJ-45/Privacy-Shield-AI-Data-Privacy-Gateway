"""Exercise the form contract with hand-labelled synthetic examples."""

from django.test import Client

from . import PipelineCase, answer


class EndToEnd(PipelineCase):
    def test_identifiers(self):
        cases = (
            ("Mobile", "+91 9876543210", "IN_PHONE_NUMBER", "PHONE"),
            ("PAN", "ABCDE1234F", "IN_PAN", "PAN"),
            ("GSTIN", "27ABCDE1234F1Z5", "IN_GSTIN", "GSTIN"),
            ("Aadhaar", "2345 6789 0124", "IN_AADHAAR", "AADHAAR"),
            ("Bank account number", "123456789012", "IN_BANK_ACCOUNT", "BANK_ACCOUNT"),
            ("Card", "4111 1111 1111 1111", "CREDIT_CARD", "CARD"),
            ("IP", "192.0.2.12", "IP_ADDRESS", "IP"),
        )
        for label, value, category, family in cases:
            with self.subTest(category=category):
                text = f"{label}: {value}."
                self.check_success(self.post(text), f"{label}: [{family}_1].", {category: 1}, text)

    def test_unicode_multiline_repeated_identifier_and_omitted_reference(self):
        text = "My name is Ravi Kumar.\nContact demo@example.com and demo@example.com. ✓"
        clean = "My name is [PERSON_1].\nContact [EMAIL_1] and [EMAIL_1]. ✓"
        reply = "  Hello [PERSON_1]!\n  Thanks, [PERSON_1]. ✓  "
        self.create.side_effect = [answer(reply)]
        self.check_success(self.post(text), clean, {"PERSON": 1, "EMAIL_ADDRESS": 2},
                           "  Hello Ravi Kumar!\n  Thanks, Ravi Kumar. ✓  ", reply)

    def test_multiline_labels_and_accented_prose_round_trip(self):
        # The current NER may also remove the field label and trailing prose.
        # Allow improved boundaries, but require privacy and exact restoration.
        text = "My name is Ravi Kumar.\nEmail: demo@example.com\nCopy: demo@example.com ✓ café"
        response = self.post(text)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data.pop("restored_response") == text)
        self.check_request(data["redacted_message"])
        for value in ("Ravi", "Kumar", "demo@example.com"):
            self.assertFalse(value in str(data))
        self.assertEqual(data["redacted_message"].count("[EMAIL_1]"), 2)

    def test_name_variations_restore_first_mention(self):
        text = "Arjun Kumar requested a report. Please send the report to Arjun. Mr. Arjun Kumar will review it."
        clean = "[PERSON_1] requested a report. Please send the report to [PERSON_1]. Mr. [PERSON_1] will review it."
        self.check_success(self.post(text), clean, {"PERSON": 3}, text.replace("to Arjun.", "to Arjun Kumar."))

    def test_no_references_in_reply(self):
        self.create.side_effect = [answer("Done.")]
        self.check_success(self.post("Contact demo@example.com."), "Contact [EMAIL_1].",
                           {"EMAIL_ADDRESS": 1}, "Done.", "Done.")

    def test_ordinary_content(self):
        for text in ("Explain how rain forms.", "Order ID 456789. Price: Rs. 25000. Quantity: 5."):
            self.check_success(self.post(text), text, {}, text)

    def test_exact_limit(self):
        text = "item " * 400
        self.check_success(self.post(text), text, {}, text)

    def test_invalid_forms(self):
        for data, status in (({}, 400), ({"message": ""}, 400), ({"message": " \t\n"}, 400),
                             ({"message": "x" * 2001}, 413)):
            response = self.client.post("/process/", data)
            self.assertEqual(response.status_code, status)
            self.assertEqual(set(response.json()), {"error"})
        self.sdk.assert_not_called()

    def test_post_required(self):
        for method in ("GET", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"):
            response = self.client.generic(method, "/process/")
            self.assertEqual(response.status_code, 405)
            self.assertEqual(response["Allow"], "POST")
        self.sdk.assert_not_called()

    def test_csrf_enforced(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/api/v1/auth/csrf/")
        data = {"message": "Please help."}
        for headers in ({}, {"HTTP_X_CSRFTOKEN": "!" * 32}):
            self.assertEqual(client.post("/process/", data, **headers).status_code, 403)
        self.sdk.assert_not_called()
        response = client.post("/process/", data, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
        self.check_success(response, data["message"], {}, data["message"])

"""Behavioral tests for the local Presidio detection service."""

from django.test import SimpleTestCase

from pii_detector.recognizers.indian import IndianBankAccountRecognizer
from pii_detector.services.detection_service import SUPPORTED_ENTITY_TYPES, detect_pii


class DetectPiiTests(SimpleTestCase):
    def assert_detected(self, text, entity_type, value):
        matches = [
            result
            for result in detect_pii(text)
            if result["entity_type"] == entity_type and result["value"] == value
        ]
        self.assertTrue(matches, f"Expected {entity_type} for the labelled sample span")
        for match in matches:
            self.assertTrue(
                text[match["start"] : match["end"]] == match["value"],
                "Returned text span did not match the labelled value",
            )
            self.assertGreaterEqual(match["score"], 0.0)
            self.assertLessEqual(match["score"], 1.0)

    def test_detects_person_name(self):
        self.assert_detected("Please contact Maria Garcia about the order.", "PERSON", "Maria Garcia")

    def test_context_recognizes_explicit_indian_name_and_repeated_reference(self):
        text = "Arjun Kumar requested a report. Please send it to Arjun. Mr. Arjun Kumar will review it."
        people = [item["value"] for item in detect_pii(text) if item["entity_type"] == "PERSON"]
        self.assertEqual(people, ["Arjun Kumar", "Arjun", "Arjun Kumar"])

    def test_detects_email_address(self):
        self.assert_detected("Send the receipt to maria.garcia@example.com.", "EMAIL_ADDRESS", "maria.garcia@example.com")

    def test_detects_phone_number(self):
        self.assert_detected("Call me at (415) 555-0136 after lunch.", "PHONE_NUMBER", "(415) 555-0136")

    def test_detects_multiple_entities(self):
        text = "My name is Jordan Lee; email jordan.lee@example.com or phone +1 212-555-0184."
        actual = {(item["entity_type"], item["value"]) for item in detect_pii(text)}
        self.assertTrue(
            {
                ("PERSON", "Jordan Lee"),
                ("EMAIL_ADDRESS", "jordan.lee@example.com"),
                ("PHONE_NUMBER", "+1 212-555-0184"),
            }.issubset(actual)
        )

    def test_detects_supported_network_and_financial_entities(self):
        self.assert_detected("Server address 192.168.1.25 is active.", "IP_ADDRESS", "192.168.1.25")
        self.assert_detected("Test card 4111 1111 1111 1111 was charged.", "CREDIT_CARD", "4111 1111 1111 1111")
        self.assertEqual(
            set(SUPPORTED_ENTITY_TYPES),
            {
                "PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "IP_ADDRESS", "CREDIT_CARD",
                "IN_PAN", "IN_AADHAAR", "IN_GSTIN", "IN_PHONE_NUMBER", "IN_BANK_ACCOUNT",
            },
        )

    def test_returns_no_entities_for_message_without_pii(self):
        self.assertEqual(detect_pii("Please leave the package by the front door."), [])

    def test_empty_input_returns_no_entities(self):
        self.assertEqual(detect_pii(""), [])

    def test_whitespace_only_input_returns_no_entities(self):
        self.assertEqual(detect_pii(" \t\n  "), [])

    def test_invalid_input_types_raise_type_error(self):
        for value in (None, 42, ["text"], b"text"):
            with self.subTest(value_type=type(value).__name__):
                with self.assertRaises(TypeError):
                    detect_pii(value)

    def test_ordinary_numbers_prices_and_order_ids_are_not_pii(self):
        text = "Order 48291 contains 3 items; subtotal $29.95; shipped in 2 days."
        self.assertEqual(detect_pii(text), [])

    def test_detects_pan_and_rejects_invalid_shapes(self):
        self.assert_detected("PAN supplied: ABCDE1234F.", "IN_PAN", "ABCDE1234F")
        invalid_samples = (
            "PAN: ABCD1234F.",
            "PAN: ABCDE12345F.",
            "PAN: XABCDE1234F9.",
        )
        for text in invalid_samples:
            with self.subTest(sample_kind="invalid PAN shape"):
                self.assertFalse(any(item["entity_type"] == "IN_PAN" for item in detect_pii(text)))

    def test_detects_aadhaar_in_supported_formats_with_verhoeff_checksum(self):
        for value in ("234567890124", "2345 6789 0124", "2345-6789-0124"):
            with self.subTest(format_kind="supported Aadhaar format"):
                self.assert_detected(f"Aadhaar: {value}.", "IN_AADHAAR", value)

    def test_rejects_aadhaar_with_invalid_checksum_or_first_digit(self):
        for value in ("234567890123", "034567890124"):
            with self.subTest(sample_kind="invalid Aadhaar checksum or prefix"):
                self.assertFalse(any(item["entity_type"] == "IN_AADHAAR" for item in detect_pii(f"Aadhaar: {value}.")))

    def test_detects_gstin_with_valid_structure_and_checksum(self):
        self.assert_detected("GSTIN: 27ABCDE1234F1Z5.", "IN_GSTIN", "27ABCDE1234F1Z5")

    def test_rejects_gstin_with_bad_structure_or_checksum(self):
        for value in ("27ABCD1234F1Z5", "27ABCDE1234F1Z6", "ABCDE1234F1Z5"):
            with self.subTest(sample_kind="invalid GSTIN"):
                self.assertFalse(any(item["entity_type"] == "IN_GSTIN" for item in detect_pii(f"GSTIN: {value}.")))

    def test_detects_indian_phone_formats_and_contextual_bare_mobile(self):
        text = "Mobile 9876543210; +91 9876543210; +91-9876543210; 91 9876543210."
        matches = [item for item in detect_pii(text) if item["entity_type"] == "IN_PHONE_NUMBER"]
        self.assertEqual(len(matches), 4)
        self.assertEqual([text[item["start"] : item["end"]] for item in matches], [
            "9876543210", "+91 9876543210", "+91-9876543210", "91 9876543210",
        ])

    def test_bare_mobile_shaped_order_id_is_not_assumed_to_be_a_phone(self):
        text = "Order 9876543210 is ready; invoice 987654321 also received."
        self.assertFalse(any(item["entity_type"] in {"IN_PHONE_NUMBER", "PHONE_NUMBER"} for item in detect_pii(text)))

    def test_detects_bank_account_only_with_nearby_account_context(self):
        text = "Bank account number 123456789012; order ID 123456789012."
        matches = [item for item in detect_pii(text) if item["entity_type"] == "IN_BANK_ACCOUNT"]
        self.assertEqual(len(matches), 1)
        self.assertEqual(text[matches[0]["start"] : matches[0]["end"]], "123456789012")

    def test_bank_account_recognizer_configuration_is_validated(self):
        with self.assertRaises(ValueError):
            IndianBankAccountRecognizer(min_digits=19, max_digits=18)
        configured = IndianBankAccountRecognizer(min_digits=10, max_digits=12, context_window=20)
        self.assertEqual((configured.min_digits, configured.max_digits, configured.context_window), (10, 12, 20))

    def test_mixed_phase_four_and_indian_pii(self):
        text = "Contact Maria Garcia at maria@example.com; PAN ABCDE1234F and mobile +91-9876543210."
        actual = {(item["entity_type"], item["value"]) for item in detect_pii(text)}
        self.assertTrue({
            ("PERSON", "Maria Garcia"),
            ("EMAIL_ADDRESS", "maria@example.com"),
            ("IN_PAN", "ABCDE1234F"),
            ("IN_PHONE_NUMBER", "+91-9876543210"),
        }.issubset(actual))

    def test_indian_bank_account_context_does_not_match_prices_or_unrelated_ids(self):
        text = "Order ID 123456789012; invoice number 987654321; total Rs 123456789."
        self.assertFalse(any(item["entity_type"] == "IN_BANK_ACCOUNT" for item in detect_pii(text)))

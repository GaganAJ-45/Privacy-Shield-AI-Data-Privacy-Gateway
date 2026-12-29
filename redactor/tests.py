"""Synthetic tests for in-memory, position-based PII redaction."""

from unittest.mock import patch

from django.test import SimpleTestCase

from entity_matcher.services.entity_matching_service import match_person_entities
from pii_detector.services.detection_service import detect_pii
from redactor.services.redaction_service import (
    RedactionValidationError,
    redact_message,
)


def detection(message, entity_type, value, occurrence=0):
    start = -1
    for _ in range(occurrence + 1):
        start = message.index(value, start + 1)
    return {
        "entity_type": entity_type,
        "value": value,
        "start": start,
        "end": start + len(value),
        "score": 0.9,
    }


class RedactionServiceTests(SimpleTestCase):
    def test_redacts_a_single_person_at_the_detected_position(self):
        message = "Arjun Kumar contacted the office."
        result = redact_message(message, [detection(message, "PERSON", "Arjun Kumar")])
        self.assertEqual(result["redacted_message"], "[PERSON_1] contacted the office.")
        self.assertTrue(result["redaction_success"])
        self.assertEqual(result["placeholder_mapping"]["[PERSON_1]"], "Arjun Kumar")
        self.assertEqual(result["redaction_count"], 1)

    def test_multiple_people_and_confident_first_name_reference(self):
        message = "Arjun Kumar met Maya Shah, then Arjun called."
        detections = [
            detection(message, "PERSON", "Arjun Kumar"),
            detection(message, "PERSON", "Maya Shah"),
            detection(message, "PERSON", "Arjun", occurrence=1),
        ]
        matches = match_person_entities(detections)
        result = redact_message(message, detections, matches)
        self.assertEqual(result["redacted_message"], "[PERSON_1] met [PERSON_2], then [PERSON_1] called.")
        self.assertEqual(result["placeholder_mapping"]["[PERSON_1]"], "Arjun Kumar")
        self.assertEqual(result["placeholder_mapping"]["[PERSON_2]"], "Maya Shah")

    def test_repeated_person_names_use_one_placeholder(self):
        message = "Maya Shah called Maya Shah."
        detections = [
            detection(message, "PERSON", "Maya Shah", 0),
            detection(message, "PERSON", "Maya Shah", 1),
        ]
        result = redact_message(message, detections)
        self.assertEqual(result["redacted_message"], "[PERSON_1] called [PERSON_1].")
        self.assertEqual(result["redaction_count"], 2)
        self.assertEqual(result["redaction_metadata"]["placeholder_occurrence_counts"]["[PERSON_1]"], 2)

    def test_medium_initial_match_is_not_merged(self):
        message = "Arjun Kumar spoke with A. Kumar."
        detections = [
            detection(message, "PERSON", "Arjun Kumar"),
            detection(message, "PERSON", "A. Kumar"),
        ]
        matches = match_person_entities(detections)
        result = redact_message(message, detections, matches)
        self.assertNotEqual(result["redacted_message"].split()[0], result["redacted_message"].split()[-1])
        self.assertEqual(result["redaction_count"], 2)
        self.assertEqual(len(result["placeholder_mapping"]), 2)

    def test_repeated_email_uses_one_placeholder(self):
        message = "Write to maya@example.test and maya@example.test."
        detections = [
            detection(message, "EMAIL_ADDRESS", "maya@example.test", 0),
            detection(message, "EMAIL_ADDRESS", "maya@example.test", 1),
        ]
        result = redact_message(message, detections, [])
        self.assertEqual(result["redacted_message"], "Write to [EMAIL_1] and [EMAIL_1].")

    def test_indian_phone_and_identifiers_use_required_placeholder_families(self):
        message = (
            "Phone +91-9876543210; PAN ABCDE1234F; Aadhaar 234567890124; "
            "GSTIN 27ABCDE1234F1Z5; bank account 123456789012."
        )
        entity_values = [
            ("IN_PHONE_NUMBER", "+91-9876543210"),
            ("IN_PAN", "ABCDE1234F"),
            ("IN_AADHAAR", "234567890124"),
            ("IN_GSTIN", "27ABCDE1234F1Z5"),
            ("IN_BANK_ACCOUNT", "123456789012"),
        ]
        result = redact_message(message, [detection(message, kind, value) for kind, value in entity_values], [])
        for placeholder in ("[PHONE_1]", "[PAN_1]", "[AADHAAR_1]", "[GSTIN_1]", "[BANK_ACCOUNT_1]"):
            self.assertIn(placeholder, result["redacted_message"])
            self.assertIn(placeholder, result["placeholder_mapping"])
        self.assertTrue(result["redaction_success"])
        self.assertNotIn("234567890124", str(result["redaction_metadata"]))

    def test_credit_card_and_ip_address_placeholders(self):
        message = "Card 4111 1111 1111 1111 connected from 192.0.2.8."
        detections = [
            detection(message, "CREDIT_CARD", "4111 1111 1111 1111"),
            detection(message, "IP_ADDRESS", "192.0.2.8"),
        ]
        result = redact_message(message, detections, [])
        self.assertEqual(result["redacted_message"], "Card [CARD_1] connected from [IP_1].")

    def test_multiple_pii_types_are_replaced_without_changing_other_text(self):
        message = "Maya Shah: call (415) 555-0136 at maya@example.test; order 48291 costs $29.95."
        detections = [
            detection(message, "PERSON", "Maya Shah"),
            detection(message, "PHONE_NUMBER", "(415) 555-0136"),
            detection(message, "EMAIL_ADDRESS", "maya@example.test"),
        ]
        result = redact_message(message, detections)
        self.assertEqual(
            result["redacted_message"],
            "[PERSON_1]: call [PHONE_1] at [EMAIL_1]; order 48291 costs $29.95.",
        )
        self.assertEqual(result["redaction_count"], 3)

    def test_uses_existing_detector_output_directly(self):
        message = "Please contact Maria Garcia at maria.garcia@example.com about order 48291."
        result = redact_message(message, detect_pii(message))
        self.assertEqual(
            result["redacted_message"],
            "Please contact [PERSON_1] at [EMAIL_1] about order 48291.",
        )

    def test_ordinary_numbers_prices_order_ids_and_invoice_numbers_are_unchanged(self):
        message = "Order 48291; invoice 73401; 3 items total $29.95."
        result = redact_message(message, [], [])
        self.assertEqual(result["redacted_message"], message)
        self.assertEqual(result["placeholder_mapping"], {})
        self.assertEqual(result["redaction_count"], 0)
        self.assertTrue(result["redaction_success"])

    def test_original_message_is_not_modified_and_spans_are_exclusive(self):
        message = "Call Maya now."
        original_copy = message[:]
        result = redact_message(message, [detection(message, "PERSON", "Maya")], [])
        self.assertEqual(message, original_copy)
        self.assertEqual(result["redacted_message"], "Call [PERSON_1] now.")

    def test_overlapping_detections_fail_closed(self):
        message = "Maya Shah arrived."
        detections = [
            detection(message, "PERSON", "Maya Shah"),
            {"entity_type": "EMAIL_ADDRESS", "value": "ya Sh", "start": 2, "end": 7},
        ]
        with self.assertRaises(RedactionValidationError) as caught:
            redact_message(message, detections, [])
        self.assertFalse(caught.exception.result["redaction_success"])
        self.assertIsNone(caught.exception.result["redacted_message"])
        self.assertEqual(caught.exception.result["placeholder_mapping"], {})
        self.assertNotIn("Maya", str(caught.exception))

    def test_invalid_spans_return_safe_failure_result(self):
        message = "Maya Shah arrived."
        invalid = {"entity_type": "PERSON", "value": "Maya Shah", "start": -2, "end": 7}
        with self.assertRaises(RedactionValidationError) as caught:
            redact_message(message, [invalid], [])
        result = caught.exception.result
        self.assertFalse(result["redaction_success"])
        self.assertIsNone(result["redacted_message"])
        self.assertTrue(result["validation_errors"])
        self.assertNotIn("Maya Shah", str(result))

    def test_inconsistent_source_value_fails_without_echoing_text(self):
        message = "Maya Shah arrived."
        invalid = {"entity_type": "PERSON", "value": "Rohan Das", "start": 0, "end": 9}
        with self.assertRaises(RedactionValidationError) as caught:
            redact_message(message, [invalid], [])
        self.assertNotIn("Rohan Das", str(caught.exception.result))

    def test_empty_message_succeeds(self):
        result = redact_message("", [], [])
        self.assertEqual(result["redacted_message"], "")
        self.assertTrue(result["redaction_success"])

    def test_mapping_is_isolated_between_requests(self):
        first = redact_message("Maya Shah", [detection("Maya Shah", "PERSON", "Maya Shah")], [])
        second = redact_message("Rohan Das", [detection("Rohan Das", "PERSON", "Rohan Das")], [])
        self.assertIsNot(first["placeholder_mapping"], second["placeholder_mapping"])
        self.assertEqual(first["placeholder_mapping"]["[PERSON_1]"], "Maya Shah")
        self.assertEqual(second["placeholder_mapping"]["[PERSON_1]"], "Rohan Das")

    def test_existing_placeholder_text_is_skipped_when_assigning_tokens(self):
        message = "Existing [PERSON_1]; Maya Shah arrived."
        result = redact_message(message, [detection(message, "PERSON", "Maya Shah")], [])
        self.assertEqual(result["redacted_message"], "Existing [PERSON_1]; [PERSON_2] arrived.")
        self.assertEqual(set(result["placeholder_mapping"]), {"[PERSON_2]"})

    def test_exact_duplicate_phone_recognizers_are_applied_once(self):
        message = "Phone +91-9876543210."
        shared = detection(message, "IN_PHONE_NUMBER", "+91-9876543210")
        duplicate = dict(shared, entity_type="PHONE_NUMBER")
        result = redact_message(message, [shared, duplicate], [])
        self.assertEqual(result["redacted_message"], "Phone [PHONE_1].")
        self.assertEqual(result["redaction_count"], 1)

    def test_validation_failure_does_not_return_partial_output(self):
        message = "Maya Shah"
        with patch("redactor.services.redaction_service._validate_redacted_result", return_value=["test validation failure"]):
            with self.assertRaises(RedactionValidationError) as caught:
                redact_message(message, [detection(message, "PERSON", "Maya Shah")], [])
        self.assertFalse(caught.exception.result["redaction_success"])
        self.assertIsNone(caught.exception.result["redacted_message"])
        self.assertEqual(caught.exception.result["placeholder_mapping"], {})

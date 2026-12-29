"""Synthetic behavioral tests for local PERSON entity matching."""

from django.test import SimpleTestCase

from entity_matcher.services.entity_matching_service import (
    MatchingThresholds,
    match_person_entities,
    normalize_name,
)


def person(name, start=None, end=None):
    detection = {"entity_type": "PERSON", "value": name}
    if start is not None:
        detection["start"] = start
    if end is not None:
        detection["end"] = end
    return detection


class EntityMatchingTests(SimpleTestCase):
    def test_exact_repeated_names_share_a_stable_id(self):
        results = match_person_entities([
            person("Arjun Kumar", 0, 11),
            person("Arjun Kumar", 24, 35),
        ])
        self.assertEqual(results[0]["entity_id"], "PERSON_1")
        self.assertEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[1]["matching_level"], "high")
        self.assertEqual((results[1]["start"], results[1]["end"]), (24, 35))

    def test_unique_first_name_reference_matches_full_name(self):
        results = match_person_entities([person("Arjun Kumar"), person("Arjun")])
        self.assertEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[1]["matching_level"], "high")
        self.assertIn("unique first-name", results[1]["matching_reason"])

    def test_first_name_before_full_name_is_not_auto_merged(self):
        results = match_person_entities([person("Arjun"), person("Arjun Kumar")])
        self.assertNotEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[0]["matching_level"], "medium")
        self.assertTrue(results[0]["possible_matches"])

    def test_initial_reference_is_a_separate_possible_match(self):
        results = match_person_entities([person("Arjun Kumar"), person("A. Kumar")])
        self.assertNotEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[1]["matching_level"], "medium")
        self.assertEqual(results[1]["possible_matches"][0]["entity_id"], results[0]["entity_id"])
        self.assertEqual(results[1]["possible_matches"][0]["normalized_name"], "arjun kumar")

    def test_titles_and_honorifics_normalize_to_the_same_person(self):
        results = match_person_entities([
            person("Dr. Arjun Kumar"),
            person("Mr Arjun Kumar"),
            person("Prof. Arjun Kumar"),
        ])
        self.assertEqual({item["entity_id"] for item in results}, {"PERSON_1"})
        self.assertEqual({item["normalized_name"] for item in results}, {"arjun kumar"})

    def test_same_first_name_with_different_people_stays_ambiguous(self):
        results = match_person_entities([
            person("Arjun Kumar"),
            person("Arjun Singh"),
            person("Arjun"),
        ])
        self.assertNotEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertNotIn(results[2]["entity_id"], {results[0]["entity_id"], results[1]["entity_id"]})
        self.assertEqual(results[2]["matching_level"], "medium")
        self.assertEqual(
            {item["entity_id"] for item in results[2]["possible_matches"]},
            {results[0]["entity_id"], results[1]["entity_id"]},
        )

    def test_similar_but_different_surnames_are_never_auto_merged(self):
        results = match_person_entities([person("Arjun Kumar"), person("Arjun Kumari")])
        self.assertNotEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[0]["matching_level"], "medium")
        self.assertEqual(results[1]["matching_level"], "medium")
        self.assertTrue(results[0]["possible_matches"])
        self.assertTrue(results[1]["possible_matches"])

    def test_high_similarity_with_matching_surname_structure_can_auto_match(self):
        results = match_person_entities([person("Jonathan Smith"), person("Jonathann Smith")])
        self.assertEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[0]["matching_level"], "high")
        self.assertEqual(results[1]["matching_level"], "high")
        self.assertIn("fuzzy", results[1]["matching_reason"])

    def test_case_punctuation_whitespace_and_titles_are_normalized(self):
        self.assertEqual(normalize_name("  Dr.   MAYA—Shah!! "), "maya shah")
        results = match_person_entities([person("Dr.   MAYA—Shah!!"), person("Maya Shah")])
        self.assertEqual(results[0]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[0]["normalized_name"], "maya shah")

    def test_empty_input_and_no_person_entities_return_empty_lists(self):
        self.assertEqual(match_person_entities([]), [])
        self.assertEqual(match_person_entities([
            {"entity_type": "EMAIL_ADDRESS", "value": "maya@example.test"},
            {"entity_type": "IN_PAN", "value": "ABCDE1234F"},
        ]), [])

    def test_unrelated_people_receive_separate_ids(self):
        results = match_person_entities([
            person("Maya Shah"),
            person("Rohan Das"),
            person("Nina Rao"),
        ])
        self.assertEqual([item["entity_id"] for item in results], ["PERSON_1", "PERSON_2", "PERSON_3"])
        self.assertEqual([item["matching_level"] for item in results], ["low", "low", "low"])

    def test_ambiguous_initials_are_not_merged(self):
        results = match_person_entities([
            person("Arjun Kumar"),
            person("Amit Kumar"),
            person("A. Kumar"),
        ])
        self.assertNotEqual(results[2]["entity_id"], results[0]["entity_id"])
        self.assertNotEqual(results[2]["entity_id"], results[1]["entity_id"])
        self.assertEqual(results[2]["matching_level"], "medium")
        self.assertEqual(len(results[2]["possible_matches"]), 2)

    def test_source_name_and_span_fields_are_preserved(self):
        result = match_person_entities([person("Ms. Maya Shah", 8, 21)])[0]
        self.assertEqual(result["original_name"], "Ms. Maya Shah")
        self.assertEqual(result["normalized_name"], "maya shah")
        self.assertEqual((result["start"], result["end"]), (8, 21))
        self.assertIn("matching_reason", result)
        self.assertIn("confidence", result)

    def test_thresholds_are_configurable_and_validated(self):
        thresholds = MatchingThresholds(high_confidence=0.95, review_confidence=0.7)
        results = match_person_entities([person("Arjun Kumar"), person("Arjun")], thresholds)
        self.assertEqual(results[0]["entity_id"], results[1]["entity_id"])
        with self.assertRaises(ValueError):
            MatchingThresholds(high_confidence=0.7, review_confidence=0.8)

    def test_invalid_input_shapes_fail_clearly(self):
        with self.assertRaises(TypeError):
            match_person_entities("not a detection list")
        with self.assertRaises(TypeError):
            match_person_entities(["not a detection mapping"])
        with self.assertRaises(TypeError):
            match_person_entities([{"entity_type": "PERSON", "value": None}])

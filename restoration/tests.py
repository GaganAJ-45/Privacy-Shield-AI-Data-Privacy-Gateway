from django.test import SimpleTestCase

from redactor.services.redaction_service import ENTITY_PLACEHOLDERS
from restoration.services.restoration_service import RestorationError, restore_response


class RestorationTests(SimpleTestCase):
    def test_single_name(self):
        self.assertEqual(restore_response("Hi [PERSON_1]!", {"[PERSON_1]": "Ravi Kumar"}),
                         "Hi Ravi Kumar!")

    def test_every_redactor_category(self):
        samples = {
            "PERSON": "Ravi Kumar", "EMAIL": "demo@example.com", "PHONE": "+1 202-555-0100",
            "PAN": "ABCDE1234F", "AADHAAR": "2345 6789 0124", "GSTIN": "27ABCDE1234F1Z5",
            "BANK_ACCOUNT": "000000000001", "CARD": "4111 1111 1111 1111", "IP": "192.0.2.1",
        }
        self.assertEqual(set(samples), set(ENTITY_PLACEHOLDERS.values()))
        mapping = {f"[{name}_1]": value for name, value in samples.items()}
        self.assertEqual(restore_response(", ".join(mapping), mapping), ", ".join(samples.values()))

    def test_repeated_adjacent_and_multidigit_tokens_preserve_formatting(self):
        response = " \t[PERSON_1],\r\n**[PERSON_10]**[PERSON_1]!\n "
        mapping = {"[PERSON_1]": "Ravi", "[PERSON_10]": "Mira"}
        self.assertEqual(restore_response(response, mapping), " \tRavi,\r\n**Mira**Ravi!\n ")

    def test_plain_text_and_empty_mapping(self):
        for text in ("", " \n", "See [1] and [Your Name].", "[Email subject](url)"):
            self.assertEqual(restore_response(text, {}), text)
            self.assertEqual(restore_response(text, {"[IP_1]": "192.0.2.1"}), text)
        with self.assertRaises(RestorationError):
            restore_response("[PERSON_1]", {})

    def test_rejects_unknown_or_damaged_tokens_without_partial_results(self):
        for bad in ("[PERSON_2]", "[OTHER_1]", "[PERSON]", "[PERSON_]", "[PERSON_X]",
                    "[person_1]", "[PERSON_01]", "[PERSON_0]", "[PERSON-1]", "[PERSON_1",
                    "PERSON_1]", "[ PERSON_1 ]", "[[PERSON_1]]", "[BANK_ACCOUNT_1x]"):
            with self.subTest(token=bad), self.assertRaises(RestorationError) as caught:
                restore_response("[PERSON_1] " + bad, {"[PERSON_1]": "Private sample"})
            self.assertNotIn("Private sample", str(caught.exception))

    def test_invalid_types(self):
        for text, mapping in ((None, {}), (b"text", {}), ("hello", None), ("hello", [])):
            with self.assertRaises(TypeError):
                restore_response(text, mapping)

    def test_email_link_restores_only_identical_known_tokens(self):
        mapping = {"[EMAIL_1]": "demo@example.org"}
        self.assertEqual(restore_response("Write to [[EMAIL_1]](mailto:[EMAIL_1]).", mapping),
                         "Write to demo@example.org.")
        for link in ("[[EMAIL_2]](mailto:[EMAIL_2])", "[[EMAIL_1]](mailto:[EMAIL_2])",
                     "[[EMAIL_1]](https://example.org)", "[[EMAIL_1]]"):
            with self.subTest(link=link), self.assertRaises(RestorationError):
                restore_response(link, mapping)

    def test_invalid_mapping_rejected_even_if_unused(self):
        for key, value in ((1, "x"), ("[OTHER_1]", "x"), ("[PHONE_0]", "x"),
                           ("[EMAIL_1]", None), ("[EMAIL_1]", "  "), ("[PAN_1]", 123)):
            with self.assertRaises(RestorationError):
                restore_response("Hello", {key: value})

    def test_substitutions_are_literal_and_nonrecursive(self):
        mapping = {"[PERSON_1]": r"[EMAIL_1]\1", "[EMAIL_1]": "demo@example.com"}
        self.assertEqual(restore_response("[PERSON_1] [EMAIL_1]", mapping),
                         r"[EMAIL_1]\1 demo@example.com")

    def test_same_token_is_isolated_between_calls(self):
        for name in ("Ravi", "Mira"):
            self.assertEqual(restore_response("[PERSON_1]", {"[PERSON_1]": name}), name)
        with self.assertRaises(RestorationError):
            restore_response("[PERSON_1]", {})

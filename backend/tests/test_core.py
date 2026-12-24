import unittest
from app.core import browser_name, generate_code, hash_password, valid_alias, valid_url, verify_password


class CoreTests(unittest.TestCase):
    def test_code(self):
        self.assertEqual(len(generate_code()), 7)
        self.assertTrue(valid_alias(generate_code()))

    def test_alias_validation(self):
        for value in ("abc", "my_link-123", "X" * 32):
            self.assertTrue(valid_alias(value))
        for value in ("x", "a/b", "foo bar", "X" * 33, "abc\n"):
            self.assertFalse(valid_alias(value))

    def test_url_validation(self):
        for value in ("https://example.com", "http://localhost:8080/path?x=1"):
            self.assertTrue(valid_url(value))
        for value in ("javascript:alert(1)", "ftp://example.com", "https://",
                      "https://user:pass@example.com", "https://example.com:bad",
                      "https://example.com/a b", "https://example.com\\evil"):
            self.assertFalse(valid_url(value))

    def test_password(self):
        stored = hash_password("test-password-123")
        self.assertTrue(verify_password("test-password-123", stored))
        self.assertFalse(verify_password("wrong-password", stored))
        self.assertNotEqual(stored, hash_password("test-password-123"))
        self.assertFalse(verify_password("test-password-123", "broken"))

    def test_browser(self):
        self.assertEqual(browser_name("Chrome/100 Edg/100"), "Edge")
        self.assertEqual(browser_name("Firefox/100"), "Firefox")
        self.assertEqual(browser_name("curl/8"), "Other")


if __name__ == "__main__":
    unittest.main()

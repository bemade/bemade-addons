"""Use case: an administrator switches a stream off, or gives it its own timeout.

Acceptance criteria
- A new stream is enabled, with no timeout of its own (0).
- ``complete()`` on a disabled stream raises ``LlmNotConfigured`` whose
  message says the stream is disabled, and sends nothing; ``_is_ready()`` is
  False for it. ``get()`` still finds it.
- A stream timeout, when set, is the ``timeout`` of the HTTP call, also on
  the retry without ``response_format``; unset, the provider's timeout is used.
- Defaults keep the 19.0.1.0.0 behaviour (existing callers notice nothing).
"""

from odoo.tests import tagged

from odoo.addons.bemade_llm.exceptions import LlmNotConfigured

from .common import PERSON_SCHEMA, FakeResponse, LlmCase

ANSWER = {"first": "Ada", "last": "Example", "method": "signature"}


@tagged("post_install", "-at_install")
class TestStreamSwitch(LlmCase):
    def test_defaults(self):
        stream = self.Stream.create({"name": "New", "code": "new_switch"})
        self.assertTrue(stream.enabled)
        self.assertFalse(stream.timeout)

    def test_disabled_refuses_before_sending(self):
        self.stream.enabled = False
        self.assertFalse(self.stream._is_ready())
        self.assertEqual(self.Stream.get("test_stream"), self.stream)
        with self.mock_post(self.ok(ANSWER)) as calls:
            with self.assertRaises(LlmNotConfigured) as caught:
                self.stream.complete("Find the person.", "x", PERSON_SCHEMA)
        self.assertIn("disabled", str(caught.exception))
        self.assertEqual(calls, [])

    def test_provider_timeout_by_default(self):
        self.local.timeout = 33
        with self.mock_post(self.ok(ANSWER)) as calls:
            self.stream.complete("Find the person.", "x", PERSON_SCHEMA)
        self.assertEqual(calls[0]["timeout"], 33)

    def test_stream_timeout_overrides(self):
        self.local.timeout = 33
        self.stream.timeout = 7
        with self.mock_post(
            FakeResponse(400, {"error": "response_format not supported"}), self.ok(ANSWER)
        ) as calls:
            self.stream.complete("Find the person.", "x", PERSON_SCHEMA)
        self.assertEqual([c["timeout"] for c in calls], [7, 7])

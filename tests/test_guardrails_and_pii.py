"""Unit tests for Golden Hour PII redaction, structured logging, and secrets."""

from __future__ import annotations

import json
import logging
import os
import unittest

from golden_hour.observability.logging import StructuredJsonFormatter
from golden_hour.security.pii_redactor import PiiRedactor
from golden_hour.security.secrets import get_secret


class SecurityAndObservabilityTest(unittest.TestCase):

  def test_pii_redactor_scrubs_personal_and_health_identifiers(self) -> None:
    redactor = PiiRedactor(enable_cloud_dlp=False)
    sample = (
        "Email glow@example.com, phone 555-867-5309, SSN 123-45-6789,"
        " DOB: 1994-05-12, MRN: PT-998877."
    )
    scrubbed = redactor.redact_text(sample)
    self.assertNotIn("glow@example.com", scrubbed)
    self.assertNotIn("555-867-5309", scrubbed)
    self.assertNotIn("123-45-6789", scrubbed)
    self.assertNotIn("1994-05-12", scrubbed)
    self.assertNotIn("PT-998877", scrubbed)
    self.assertIn("[REDACTED_EMAIL]", scrubbed)
    self.assertIn("[REDACTED_DOB]", scrubbed)
    self.assertIn("[REDACTED_MEDICAL_ID]", scrubbed)

  def test_structured_json_formatter_emits_scrubbed_json(self) -> None:
    formatter = StructuredJsonFormatter()
    record = logging.LogRecord(
        name="golden_hour.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Planned tool intent for glow@example.com",
        args=(),
        exc_info=None,
    )
    record.event_type = "tool_intent"
    record.correlation_id = "gh123456abcd"
    record.planned_args = {"note": "reach me at 555-234-5678"}

    parsed = json.loads(formatter.format(record))
    self.assertEqual(parsed["severity"], "INFO")
    self.assertEqual(parsed["event_type"], "tool_intent")
    self.assertEqual(parsed["correlation_id"], "gh123456abcd")
    self.assertNotIn("glow@example.com", parsed["message"])
    self.assertNotIn("555-234-5678", parsed["planned_args"]["note"])

  def test_secret_retrieval_reads_env_without_hardcoding(self) -> None:
    os.environ["GOLDEN_HOUR_TEST_SECRET"] = "synthetic-placeholder-value"
    try:
      value = get_secret(
          secret_name="nonexistent-secret",
          env_var="GOLDEN_HOUR_TEST_SECRET",
          project_id=None,
      )
      self.assertEqual(value, "synthetic-placeholder-value")
    finally:
      os.environ.pop("GOLDEN_HOUR_TEST_SECRET", None)


if __name__ == "__main__":
  unittest.main()

"""Phase 2 integrations — thin wrappers around the blueprint's open-source libs.

Every wrapper in this package follows the same contract:
- Imports of the third-party library happen INSIDE the function, so importing
  this package never fails when a library is missing.
- If credentials / configuration are missing, the wrapper raises a
  RuntimeError with a clear message. It never silently does nothing.
- Nothing here publishes to a platform unless that platform is explicitly
  enabled AND configured. New platforms stay disabled by default.
- Unofficial APIs (TikTokApi) are research-only: there is deliberately no
  posting function in `tiktok_research.py`.
"""

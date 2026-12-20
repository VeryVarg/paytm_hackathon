# Vendored third-party code

Files here are copied unchanged from a published npm package and pinned by hash. The guardrail
`tests/guardrails/test_vendor.py` fails if a file changes without this record being updated on purpose.

| File | Package | Version | SHA-256 of the file |
|---|---|---|---|
| supabase.js | @supabase/supabase-js (MIT) | 2.120.1 | cd6b2c20154d569a06b18f3e73493db0e2d59b2ae44dd8317a046a8613ca5246 |

How it was obtained (2026-12-20): `npm pack @supabase/supabase-js@2.120.1`, which runs no install scripts;
the tarball's sha512 matched the integrity value npm publishes for that version
(`sha512-l1a9R/CWyEzjoxhEiYOr80RnX2znPHOZBJetxDjOV/CqJx+O0KPLXY9plsahFL7rs0OgNYQB4gOfijDAL7x9QQ==`);
the file is `package/dist/umd/supabase.js` from that tarball. The license is in `SUPABASE-LICENSE.txt`.

To upgrade: repeat the steps for the new version, replace the file, update the version and hash above.

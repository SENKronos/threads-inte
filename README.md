---
title: Threads Inte
emoji: "🧠"
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# Threads Inte

Threads Inte is a cyber research lab interface for public web product intelligence
and public username OSINT workflows.

## Runtime model

- Public Hugging Face mode keeps the app lightweight and works without browser binaries.
- Local power mode can render public JavaScript pages only when enabled locally with
  `THREADS_INTE_LOCAL_POWER=1`.
- Blocked, CAPTCHA, WAF, credentialed, region-blocked, and unverified sources are not
  bypassed. They are diagnosed and moved to the Manual Review Queue.

## Intelligence layers

- Product matching with model/spec/length checks.
- Field-level confidence for name, price, currency, image, seller, specs, reviews, and availability.
- Market intelligence with price bands, deal scoring, source comparison, and currency summary.
- Risk intelligence for counterfeit-like pricing, suspicious sellers, weak evidence, and review anomalies.
- Export-only history through JSON, CSV, Excel, and standalone HTML reports.

Use responsibly and only against public information, authorized targets, and sites whose
terms allow automated access.

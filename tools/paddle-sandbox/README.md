# Kartela sandbox handoff

This experiment is separate from the public website. Use a dedicated staging operator, a fictional clinic with a .test hostname and an isolated database. Keep DREAM free. Never copy production access keys or real records into staging.

1. In Paddle sandbox create monthly EUR prices for Klinika and Pro. Match the agreed total to the operator price including tax. The local defaults are €39 and €79. No discount or proration is supported.
2. On a separate test origin serve a copy of index.html with the public test_ client token. Use that URL for the sandbox default payment link. Never put an API key in HTML.
3. Set the staging operator environment only. PADDLE_SANDBOX_KEY is a sandbox API key with transaction read and write access. PADDLE_SANDBOX_SECRET is the notification signing secret. Set PADDLE_TEST_INSTALLATION to the confirmed synthetic installation ID and PADDLE_SANDBOX_KLINIKA and PADDLE_SANDBOX_PRO to the matching price IDs. These are intentionally absent from production Compose.
4. Route transaction.completed to the staging operator at /sandbox/paddle/events/ over HTTPS. Keep the operator UI private. The clinic must have the same package applied and no free pilot. Use an expired paid-through date to demonstrate reopening.
5. As the authenticated operator POST /sandbox/paddle/<clinic primary key>/checkout/ with CSRF protection. Open the returned checkout URL and use a Paddle test card. Check the confirmed date on both installations and sign in as the synthetic clinic owner. Repeat delivery and verify the date does not advance twice.
6. Sandbox only. The receiver verifies signed events and retrieves the transaction. It uses the absolute billing period and skips covered dates. Test first payments and renewals against provider payloads before relying on this. Missing periods fail closed. Live use still requires persisted order, customer and subscription binding, replay history, retry reconciliation, refund and dispute policies, authenticated return and merchant approval.

References
- https://developer.paddle.com/build/transactions/default-payment-link/
- https://developer.paddle.com/webhooks/about/signature-verification/
- https://developer.paddle.com/webhooks/transactions/transaction-completed/

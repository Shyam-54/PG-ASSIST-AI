# PGAssist AI
Speak. Track. Collect. Manage.

Runnable single-hostel MVP: FastAPI, SQLite, responsive HTML/CSS/JavaScript, CSS 3D illustrations. No Node build required.

## macOS quick start
Extract the zip, open Terminal in the project directory, then run `bash start.sh`. Open http://127.0.0.1:8000. Python 3.10+ is required. The script creates a virtual environment, installs requirements, copies `.env.example` if needed, and launches the server. Stop with Ctrl+C.

Demo accounts: `owner` / `demo1234`; `student` / `demo1234`. The demo student starts with a ₹6,500 unpaid rent invoice. All 30 residents and transactions are synthetic. Try a partial payment and full payment, then log in as owner to check the dashboard and reminder cancellation. Upload a QR in Payment settings; upload payment proof from the student account and independently verify before approving.

## Live gateway setup (not end-to-end tested)
Use a **new, separate database**; never reuse demo records or passwords. Set `PG_DB` to a new file, `PAYMENT_MODE=live`, a strong `OWNER_PASSWORD`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` in `.env`. Set up a merchant account and payment capture in Razorpay, initially using its test credentials. Deploy behind HTTPS and configure the provider webhook to `/api/webhook` for `payment.captured`, `payment.failed`, `refund.processed`. Create students and their login credentials through the owner portal. Checkout is opened via Razorpay Standard Checkout; server verifies checkout signatures and fetches captured payments, or receives signed webhook events. Database uses integer paise, unique references and serialized transactions. Do not expose localhost to the internet without production hardening.

Official docs: https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps and https://razorpay.com/docs/webhooks/

Static owner QR/UPI intent is not automatic verification. Owner must compare payment amount and UTR against actual bank credits before approving. Gateway refunds update net paid amounts; gateway fees are stored when supplied by the provider. Live merchant onboarding, actual settlements and dynamic gateway QR creation are not implemented/tested. Existing pending checkout orders can be retried for the same amount. Contact owner for mismatches; production needs a reconciliation workflow for competing payment channels and overpayments.

## Implemented features
Owner and student login and role access, student creation, unique beds, monthly invoices (created on startup/data access), full/partial payments, QR upload, UPI intent, screenshot/UTR verification, local demo checkout including failed attempts, signed Razorpay webhook and checkout verification, refund event handling, receipt downloads (text), expense logging, monthly metrics, CSV report, audit trail, reminder preview and manual copy. Voice transcription uses browser speech recognition with typed fallback; transaction extraction uses English numeric rule patterns, not an LLM. Browser language selection is available, but Telugu/Hindi semantic extraction is not implemented. Voice questions return a general database summary. Dashboard refreshes periodically. Reminder records are generated on application access; no background messaging service is running.

## Tests
`python -m pip install pytest httpx` then `PYTHONPATH=. pytest -q`. API docs at http://127.0.0.1:8000/docs.

## Limitations / next phase
This is a local MVP, not a production-certified payment product. No original source archive was provided; built from the specification. Actual WhatsApp/SMS delivery, secure per-invoice public payment links, dynamic merchant QR, Cashfree, settlement reconciliation, OCR, PDF/XLSX reports, full resident editing/check-out, 3D room editor, forecasting, budgets, PostgreSQL migrations, multi-tenant isolation, production rate limiting, and comprehensive security review remain future work. Manual voice payments should only be recorded for independently verified money not already captured by the gateway. Static QR is displayed but cannot independently confirm payment. Use a fresh database for live/test provider deployment. Do not publish demo credentials or real student data. No browser-based visual or live gateway end-to-end testing was performed.

### Updated voice accounting
Analyze a command, review the extracted total and projected remaining monthly balance, then confirm. The whole batch saves atomically; repeat confirmation cannot duplicate it. After saving, the assistant displays and optionally speaks the updated totals. English numeric and common number-word commands are supported. Remaining amount is monthly recorded receipts minus expenses and gateway fees, not a verified bank balance. Existing SQLite databases are migrated automatically on startup; back up your database before replacing the source files.

PGAssist AI
Speak. Track. Collect. Manage.

PGAssist AI is a voice-powered hostel and paying guest (PG) financial management platform that simplifies rent collection, expense tracking and financial accounting. It was inspired by a conversation with a hostel owner who identified repetitive rent reminders and manual financial record-keeping as everyday challenges.
Key Features
- Voice accounting: Record payments and multiple expenses using English voice commands or typed input. Review extracted transactions and totals before saving.
- Financial dashboard: Automatically track rent collected, pending dues, expenses and remaining monthly balance.
- Smart UPI payments: Display the owner's QR code, support UPI payment intent and Razorpay checkout integration.
- Payment verification: Verify gateway payments on the server, prevent duplicate records and update outstanding dues. Static QR payments require independent owner verification.
- Student portal: View rent dues, make full or partial payments, submit payment proof and download text receipts.
- Rent reminders: Generate reminder records and message previews, and cancel pending reminders after full payment.
- Student management: Register students, assign beds and configure monthly rent and due dates.
- Reports and security: CSV exports, audit logs, role-based access and payment signature verification.
- Responsive interface: Light/dark themes, CSS 3D illustrations and animated voice controls.
How It Works
1. The owner registers students and configures rent amounts and due dates.
2. PGAssist AI generates rent dues and reminder records.
3. Students pay online or submit payment proof for verification.
4. Confirmed payments update outstanding rent and financial records.
5. The owner records expenses through voice commands or manual input.
6. The dashboard recalculates the monthly remaining amount.
Voice Accounting Example
Say or type: Spent three thousand on vegetables, 1200 on gas and 800 on cleaning.
Expense	Amount
Vegetables	₹3,000
Gas	₹1,200
Cleaning	₹800
Total	₹5,000
Review the extracted transactions and projected balance, then confirm. The batch is saved atomically, and repeat confirmation cannot duplicate it. The assistant displays and can speak the updated financial summary.

Remaining monthly amount = Recorded income − Expenses − Gateway fees. This is recorded monthly net cash flow, not a verified bank balance.
Technology Stack
Layer	Technology
Frontend	HTML, CSS, JavaScript
Backend	Python, FastAPI, Uvicorn
Database	SQLite (integer paise for money)
Voice	Browser Speech Recognition and Speech Synthesis
NLP	Rule-based English transaction extraction
Payments	Razorpay, UPI, signed webhooks
Testing	Pytest, HTTPX
Installation and Setup (macOS)
Requires Python 3.10 or later. No Node.js build is required.

Extract the project ZIP, open the project folder in Terminal or VS Code, and run:
chmod +x start.sh
bash start.sh
The script creates a virtual environment, installs dependencies, initializes the environment configuration and launches the server.

Open http://127.0.0.1:8000.

API documentation: http://127.0.0.1:8000/docs.

Stop the server with Ctrl+C.
Local Demo Accounts
Role	Username	Password
Owner	owner	demo1234
Student	student	demo1234
The demo includes 30 synthetic students. The demo student starts with ₹6,500 outstanding rent. These credentials are for local demonstration only.
Project Structure
PGAssist-AI/
├── app.py
├── requirements.txt
├── start.sh
├── .env.example
├── .gitignore
├── static/
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tests/
│   └── test_app.py
└── README.md
Payment Configuration
Demo mode does not require merchant credentials. For gateway integration, configure a fresh database and strong owner password in .env, alongside the following settings:
PAYMENT_MODE=live
PG_DB=live.db
OWNER_PASSWORD=replace_with_a_strong_password
RAZORPAY_KEY_ID=your_key_id
RAZORPAY_KEY_SECRET=your_key_secret
RAZORPAY_WEBHOOK_SECRET=your_webhook_secret
Start with provider test credentials. Configure the HTTPS webhook endpoint /api/webhook for payment.captured, payment.failed and refund.processed. Never commit .env, credentials or real student records to GitHub. Live payments require end-to-end verification and production security hardening before use.

See Razorpay integration documentation and webhook documentation.
Running Tests
source .venv/bin/activate
python -m pip install pytest httpx
PYTHONPATH=. pytest -q
Tests cover payment processing, access control, signed webhooks and voice-accounting calculations. Back up existing SQLite databases before upgrading.
Current Limitations and Future Enhancements
This is a single-hostel MVP, not a production-certified financial product. Live payment settlement and browser voice behavior have not been tested end to end. Automatic WhatsApp/SMS delivery is not implemented; reminders currently support previews and manual sharing. An uploaded static QR code cannot automatically verify receipt of money. The current transaction parser supports English, including common number words, rather than an LLM or full multilingual understanding.

Future enhancements include Telugu and Hindi transaction parsing, automated messaging, dynamic merchant QR codes, OCR, financial forecasting, PostgreSQL support, multi-hostel management and advanced reports.
Project Vision
Make hostel financial management simpler, more transparent and accessible through voice-first accounting and reliable automation.

# Supplier VAT Validation System

Automated UK supplier onboarding system that validates VAT numbers using HMRC API, sends reports to finance teams, and automatically emails suppliers with invalid VAT numbers.

## Features

- ✅ Reads supplier data from Google Sheets
- ✅ Validates UK VAT numbers with HMRC API v2.0
- ✅ OAuth 2.0 authentication
- ✅ Generates CSV validation reports
- ✅ Sends report to finance manager
- ✅ Auto-emails suppliers with invalid VAT numbers
- ✅ Provides consultation reference number as proof of check

## How It Works

1. **Reads** supplier data from Google Sheets (name, VAT number, contact email)
2. **Validates** each VAT number using HMRC API
3. **Generates** CSV report with all validation results
4. **Emails** report to finance manager
5. **Sends** follow-up emails to suppliers with invalid VAT numbers

## Requirements

- Python 3.6+
- HMRC Developer Hub registration
- HMRC OAuth 2.0 credentials

## Setup

1. Clone this repository
2. Install dependencies: `pip install -r requirements.txt`
3. Copy `config.py.example` to `config.py`
4. Add your credentials to `config.py`
5. Create Google Sheet with "Suppliers" tab
6. Run: `python vat_validation.py`

## Google Sheet Structure

| Column | Field | Example |
|--------|-------|---------|
| A | Supplier_Name | Acme Supplies Ltd |
| B | VAT_Number | GB123456789 |
| C | Contact_Email | finance@acme.co.uk |

## Configuration

Create `config.py` with:

```python
GMAIL_USER = "your_email@gmail.com"
GMAIL_PASSWORD = "your_app_password"
ALERT_EMAIL = "manager@company.com"
HMRC_CLIENT_ID = "your_client_id"
HMRC_CLIENT_SECRET = "your_client_secret"
HMRC_REQUESTER_VRN = "your_company_vat"

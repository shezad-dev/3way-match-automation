#!/usr/bin/env python3
"""
Supplier VAT Validation & Follow-up System with Full HMRC API Integration
Requires HMRC Developer Hub registration and OAuth 2.0 credentials
"""

import urllib.request
import urllib.parse
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
import os
import csv
import io

# ============ CONFIGURATION ============

SHEET_ID = "YOUR_SHEET_ID_HERE"

# HMRC API Credentials (get these from HMRC Developer Hub after registration)
HMRC_CLIENT_ID = "your_client_id_here"
HMRC_CLIENT_SECRET = "your_client_secret_here"
HMRC_REQUESTER_VRN = "your_own_vat_number"  # Your company's VAT number for verified checks

# Email credentials
try:
    from config import GMAIL_USER, GMAIL_PASSWORD, ALERT_EMAIL
except ImportError:
    GMAIL_USER = os.environ.get('GMAIL_USER')
    GMAIL_PASSWORD = os.environ.get('GMAIL_PASSWORD')
    ALERT_EMAIL = os.environ.get('ALERT_EMAIL')

# HMRC API URLs
HMRC_SANDBOX_URL = "https://test-api.service.hmrc.gov.uk"
HMRC_PRODUCTION_URL = "https://api.service.hmrc.gov.uk"

# Set to True only after testing in sandbox and getting production approval
USE_PRODUCTION = False

def get_base_url():
    """Return the correct HMRC base URL based on environment"""
    return HMRC_PRODUCTION_URL if USE_PRODUCTION else HMRC_SANDBOX_URL

# ============ READ GOOGLE SHEET ============

def read_sheet(sheet_name):
    try:
        url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet={sheet_name}"
        headers = {'User-Agent': 'Mozilla/5.0'}
        req = urllib.request.Request(url, headers=headers)
        response = urllib.request.urlopen(req)
        data = response.read().decode('utf-8')
        
        lines = data.strip().split('\n')
        result = []
        for line in lines:
            parts = []
            current = ''
            in_quotes = False
            for char in line:
                if char == '"' and not in_quotes:
                    in_quotes = True
                elif char == '"' and in_quotes:
                    in_quotes = False
                elif char == ',' and not in_quotes:
                    parts.append(current.strip())
                    current = ''
                else:
                    current += char
            parts.append(current.strip())
            result.append(parts)
        return result
    except Exception as e:
        print(f"❌ Error reading sheet: {e}")
        return None

# ============ HMRC OAUTH TOKEN ============

def get_hmrc_token():
    """
    Get OAuth 2.0 access token from HMRC using client credentials
    """
    try:
        token_url = f"{get_base_url()}/oauth/token"
        
        data = urllib.parse.urlencode({
            'grant_type': 'client_credentials',
            'client_id': HMRC_CLIENT_ID,
            'client_secret': HMRC_CLIENT_SECRET,
            'scope': 'read:vat'
        }).encode('utf-8')
        
        req = urllib.request.Request(token_url, data=data, method='POST')
        req.add_header('Content-Type', 'application/x-www-form-urlencoded')
        
        response = urllib.request.urlopen(req)
        result = json.loads(response.read().decode('utf-8'))
        
        token = result.get('access_token')
        if not token:
            print("❌ Failed to get access token")
            return None
        
        print(f"✅ OAuth token obtained")
        return token
    except Exception as e:
        print(f"❌ Token error: {e}")
        return None

# ============ HMRC VAT VALIDATION ============

def validate_vat_hmrc(vat_number, token):
    """
    Validate a UK VAT number using HMRC API v2.0
    Returns: (is_valid, company_name, address, consultation_number, notes)
    """
    base_url = get_base_url()
    vat = vat_number.strip().upper().replace(' ', '')
    
    if vat.startswith('GB'):
        vat = vat[2:]
    
    if not vat.isdigit() or len(vat) not in (9, 12):
        return (False, None, None, None, f"Invalid format: must be 9-12 digits")
    
    # Use verified check endpoint (with requesterVrn) to get consultation number
    url = f"{base_url}/organisations/vat/check-vat-number/lookup/{vat}/{HMRC_REQUESTER_VRN}"
    
    try:
        req = urllib.request.Request(url)
        req.add_header('Accept', 'application/vnd.hmrc.2.0+json')
        req.add_header('Authorization', f'Bearer {token}')
        
        response = urllib.request.urlopen(req)
        data = response.read().decode('utf-8')
        result = json.loads(data)
        
        target = result.get('target', {})
        name = target.get('name')
        address = target.get('address', {})
        address_str = f"{address.get('line1', '')}, {address.get('postcode', '')}".strip(', ')
        consultation_number = result.get('consultationNumber')
        
        return (True, name, address_str, consultation_number, "Valid VAT number")
        
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8')
        try:
            error_json = json.loads(error_body)
            error_msg = error_json.get('message', str(e))
        except:
            error_msg = str(e)
        
        if e.code == 404:
            return (False, None, None, None, "VAT number not found in HMRC system")
        elif e.code == 400:
            return (False, None, None, None, f"Invalid request: {error_msg}")
        elif e.code == 403:
            return (False, None, None, None, "Authentication failed - check credentials")
        else:
            return (False, None, None, None, f"Error {e.code}: {error_msg}")
    except Exception as e:
        return (False, None, None, None, f"Error: {str(e)}")

# ============ EMAIL FUNCTIONS ============

def send_email(to_address, subject, body, attachment=None, filename=None):
    try:
        msg = MIMEMultipart()
        msg['From'] = GMAIL_USER
        msg['To'] = to_address
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        
        if attachment and filename:
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(attachment)
            encoders.encode_base64(part)
            part.add_header('Content-Disposition', f'attachment; filename={filename}')
            msg.attach(part)
        
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(GMAIL_USER, GMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        print(f"❌ Email failed: {e}")
        return False

def send_supplier_followup(supplier_name, vat_number, contact_email, notes):
    body = f"""
Dear {supplier_name},

We recently reviewed your supplier onboarding documents and found an issue with the VAT number you provided.

VAT Number Provided: {vat_number}
Issue: {notes}

Please verify your VAT number and send us the correct one. You can verify your VAT number here:
https://www.gov.uk/check-uk-vat-number

Once corrected, please reply to this email with the updated VAT number.

Thank you,
Finance Department
"""
    return send_email(
        contact_email,
        f"Action Required: VAT Number Correction - {supplier_name}",
        body
    )

def send_manager_alert(invalid_suppliers):
    body = f"""
⚠️ SUPPLIER VAT VALIDATION ALERT
================================

📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

{len(invalid_suppliers)} supplier(s) failed HMRC VAT validation.

Follow-up emails have been sent to each supplier requesting corrected VAT numbers.

🔴 INVALID SUPPLIERS:
"""
    for s in invalid_suppliers:
        body += f"""
--------------------------------
Supplier: {s.get('name', 'Unknown')}
VAT Number: {s.get('vat', 'Unknown')}
Contact Email: {s.get('email', 'Not provided')}
Issue: {s.get('notes', 'Validation failed')}
Consultation Number: {s.get('consultation_number', 'N/A')}
Status: Follow-up email sent ✓
"""
    
    body += """
================================
Action Required: Review invalid suppliers. If no response within 5 days, follow up manually.
"""
    return send_email(
        ALERT_EMAIL,
        f"⚠️ HMRC VAT Alert: {len(invalid_suppliers)} suppliers need attention",
        body
    )

def generate_csv_report(validation_results):
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(['SUPPLIER_VALIDATION_REPORT'])
    writer.writerow([f'Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'])
    writer.writerow([])
    writer.writerow([
        'Supplier_Name', 'VAT_Number', 'Contact_Email', 'Validation_Status',
        'Company_Name', 'Address', 'Consultation_Number', 'Validated_By', 'Date', 'Notes'
    ])
    
    for result in validation_results:
        writer.writerow([
            result.get('name', ''),
            result.get('vat', ''),
            result.get('email', ''),
            result.get('status', ''),
            result.get('company_name', ''),
            result.get('address', ''),
            result.get('consultation_number', ''),
            result.get('validated_by', ''),
            result.get('validated_date', ''),
            result.get('notes', '')
        ])
    
    return output.getvalue()

# ============ MAIN ============

def run_supplier_validation():
    print("\n" + "="*70)
    print("  SUPPLIER VAT VALIDATION & FOLLOW-UP SYSTEM")
    print("  WITH FULL HMRC API INTEGRATION")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70 + "\n")
    
    print("🔑 Getting HMRC OAuth token...")
    token = get_hmrc_token()
    if not token:
        print("❌ Failed to authenticate with HMRC. Check your credentials.")
        return
    
    print("📥 Reading suppliers from Google Sheets...")
    data = read_sheet("Suppliers")
    
    if not data or len(data) <= 1:
        print("❌ No supplier data found. Check 'Suppliers' tab.")
        return
    
    supplier_rows = data[1:]
    print(f"✅ Found {len(supplier_rows)} suppliers to validate\n")
    
    print("🔍 Validating VAT numbers with HMRC API...\n")
    
    validation_results = []
    invalid_suppliers = []
    valid_count = 0
    invalid_count = 0
    error_count = 0
    
    print("-"*100)
    print(f"{'Supplier':<25} {'VAT':<15} {'Status':<12} {'Consultation'}")
    print("-"*100)
    
    for idx, row in enumerate(supplier_rows, 1):
        if len(row) < 2:
            continue
        
        name = row[0] if row[0] else f"Supplier_{idx}"
        vat = row[1] if len(row) > 1 and row[1] else ""
        email = row[2] if len(row) > 2 and row[2] else ""
        
        if not vat:
            status = "❌ INVALID"
            notes = "No VAT number provided"
            is_valid = False
            company_name = ""
            address = ""
            consultation_number = ""
            error_count += 1
        else:
            is_valid, company_name, address, consultation_number, notes = validate_vat_hmrc(vat, token)
            if is_valid:
                status = "✅ VALID"
                valid_count += 1
            else:
                status = "❌ INVALID"
                invalid_count += 1
        
        print(f"{name[:24]:<25} {vat:<15} {status:<12} {consultation_number if consultation_number else ''}")
        
        result = {
            'name': name,
            'vat': vat,
            'email': email,
            'status': status,
            'company_name': company_name if company_name else '',
            'address': address if address else '',
            'consultation_number': consultation_number if consultation_number else '',
            'validated_by': GMAIL_USER,
            'validated_date': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'notes': notes if notes else 'Valid'
        }
        
        if not is_valid:
            invalid_suppliers.append(result)
            if email:
                print(f"📧 Sending follow-up email to {name}...")
                send_supplier_followup(name, vat, email, notes)
            else:
                print(f"⚠️  No email provided for {name} - cannot send follow-up")
        
        validation_results.append(result)
    
    print("-"*100)
    
    # Summary
    print("\n" + "="*70)
    print("📊 SUMMARY")
    print("="*70)
    print(f"Total Suppliers:      {len(supplier_rows)}")
    print(f"Valid VAT Numbers:    {valid_count}")
    print(f"Invalid VAT Numbers:  {invalid_count}")
    print(f"Errors:               {error_count}")
    if invalid_suppliers:
        print(f"Follow-up emails sent: {len([s for s in invalid_suppliers if s.get('email')])}")
    print("="*70 + "\n")
    
    if invalid_suppliers:
        print(f"⚠️  {invalid_count} suppliers failed HMRC validation.")
        print("📧 Follow-up emails sent to suppliers with invalid VAT numbers.")
        print("📧 Alert email sent to manager.")
    
    # Generate CSV report
    csv_data = generate_csv_report(validation_results)
    filename = f"supplier_validation_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    
    # Send report to manager
    body = f"""
SUPPLIER VAT VALIDATION REPORT - HMRC API
================================

📅 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
🔗 Source: HMRC Check a UK VAT Number API v2.0

📊 Summary:
- Total Suppliers: {len(supplier_rows)}
- Valid VAT Numbers: {valid_count}
- Invalid VAT Numbers: {invalid_count}
- Errors: {error_count}
- Follow-up emails sent: {len([s for s in invalid_suppliers if s.get('email')])}

📎 Attached: {filename}
"""
    
    print("\n📧 Sending report to manager...")
    send_email(
        ALERT_EMAIL,
        f"HMRC VAT Validation Report: {valid_count} valid, {invalid_count} invalid",
        body,
        csv_data.encode('utf-8'),
        filename
    )
    
    if invalid_suppliers:
        print("\n📧 Sending alert to manager...")
        send_manager_alert(invalid_suppliers)
    
    print("\n✅ Validation complete.")
    print("\n" + "="*70)
    print("  SUMMARY OF ACTIONS TAKEN")
    print("="*70)
    print(f"✅ Valid suppliers: {valid_count}")
    print(f"❌ Invalid suppliers: {invalid_count}")
    print(f"📧 Follow-up emails sent to suppliers: {len([s for s in invalid_suppliers if s.get('email')])}")
    print(f"📧 Report sent to manager: {ALERT_EMAIL}")
    print("="*70)

# ============ RUN ============

if __name__ == "__main__":
    run_supplier_validation()

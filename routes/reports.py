# routes/reports.py
from flask import Blueprint, render_template, request, jsonify, send_file
import os
import csv
import json
import time
import io
from datetime import datetime
from utils.database import read_assigned_numbers, allowed_file, clean_phone_number
from flask import current_app
import codecs

reports_bp = Blueprint('reports', __name__)

# Constants for file storage
REPORT_DATA_CSV = 'saved_reports.csv'
ALLOWED_APPS_CSV = 'allowed_apps.csv'
UPLOAD_PROGRESS_FILE = 'upload_progress.json'

def get_allowed_apps_path():
    return os.path.join(current_app.config['UPLOAD_FOLDER'], ALLOWED_APPS_CSV)

def get_report_data_path():
    return os.path.join(current_app.config['UPLOAD_FOLDER'], REPORT_DATA_CSV)

def get_progress_file_path():
    return os.path.join(current_app.config['UPLOAD_FOLDER'], UPLOAD_PROGRESS_FILE)

def update_upload_progress(stage, percentage, message, status="processing"):
    try:
        progress_data = {
            'stage': stage,
            'percentage': percentage,
            'message': message,
            'status': status,
            'timestamp': datetime.now().isoformat()
        }
        
        progress_path = get_progress_file_path()
        with open(progress_path, 'w') as f:
            json.dump(progress_data, f)
            
    except Exception as e:
        print(f"Error updating progress: {e}")

def clear_upload_progress():
    try:
        progress_path = get_progress_file_path()
        if os.path.exists(progress_path):
            os.remove(progress_path)
    except Exception as e:
        print(f"Error clearing progress: {e}")

def load_allowed_apps():
    try:
        apps_path = get_allowed_apps_path()
        if os.path.exists(apps_path):
            with open(apps_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                apps = [row['app_name'] for row in reader]
            return apps
        else:
            default_apps = [
                'facebook', 'whatsapp', 'instagram', 'twitter', 'tiktok',
                'microsoft', 'google', 'apple', 'netflix', 'amazon',
                'uber', 'airbnb', 'spotify', 'paypal', 'telegram',
                'snapchat', 'linkedin', 'youtube', 'gmail', 'outlook',
                'unknown', 'sinch', 'twitch', 'healthsafe', 'sleeper',
                'goat', 'samsung', 'shein', 'docusign', 'western union'
            ]
            save_allowed_apps(default_apps)
            return default_apps
    except Exception as e:
        print(f"Error loading allowed apps: {e}")
        return []

def save_allowed_apps(apps_list):
    try:
        apps_path = get_allowed_apps_path()
        with open(apps_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['app_name'])
            for app in apps_list:
                writer.writerow([app])
        return True
    except Exception as e:
        print(f"Error saving allowed apps: {e}")
        return False

def clean_csv_headers(file_path):
    """Clean CSV file headers by removing extra spaces"""
    try:
        # Read the file content
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Split into lines
        lines = content.strip().split('\n')
        
        if not lines:
            return False, "Empty file"
        
        # Clean the header row (first line)
        header_line = lines[0]
        # Remove spaces after commas and trim
        cleaned_header = ','.join([col.strip() for col in header_line.split(',')])
        lines[0] = cleaned_header
        
        # Write back the cleaned content
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        
        return True, "Headers cleaned"
    
    except Exception as e:
        return False, str(e)

def parse_text_data(text_data):
    print("🔍 Parsing text data...")
    
    transactions = []
    lines = text_data.strip().split('\n')
    
    for line_num, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
            
        try:
            # Split by tabs or multiple spaces
            parts = [part.strip() for part in line.split('\t') if part.strip()]
            if len(parts) < 4:
                # Try splitting by multiple spaces
                parts = [part.strip() for part in line.split() if part.strip()]
            
            if len(parts) >= 4:
                number = clean_phone_number(parts[0])
                app = parts[1]
                amount = parts[2]
                date_str = parts[3]
                
                # Parse date - handle different formats
                date = None
                try:
                    # Try parsing the date (ignore time part if present)
                    if ' ' in date_str:
                        date_str = date_str.split(' ')[0]
                    
                    # Try different date formats
                    for fmt in ['%Y-%m-%d', '%m/%d/%Y', '%d/%m/%Y']:
                        try:
                            date_obj = datetime.strptime(date_str, fmt)
                            date = date_obj.strftime('%Y-%m-%d')
                            break
                        except ValueError:
                            continue
                    
                    if not date:
                        print(f"⚠️ Could not parse date: {date_str}")
                        continue
                        
                except Exception as e:
                    print(f"⚠️ Date parsing error: {e}")
                    continue
                
                # Validate amount
                try:
                    amount_float = float(amount)
                except ValueError:
                    print(f"⚠️ Invalid amount: {amount}")
                    continue
                
                if number and app and date and amount_float:
                    transactions.append({
                        'Number': number,
                        'App': app,
                        'Amount': amount_float,
                        'Date': date
                    })
                else:
                    print(f"⚠️ Missing data in line {line_num}: {line}")
                    
            else:
                print(f"⚠️ Invalid format in line {line_num}: {line}")
                
        except Exception as e:
            print(f"❌ Error parsing line {line_num}: {e}")
            continue
    
    print(f"✅ Parsed {len(transactions)} valid transactions from {len(lines)} lines")
    return transactions

def detect_file_encoding(file_bytes):
    """Try to detect file encoding"""
    encodings_to_try = [
        'utf-8-sig',  # UTF-8 with BOM
        'utf-8',
        'latin-1',
        'iso-8859-1',
        'cp1252',
        'cp1250',
        'ascii'
    ]
    
    for encoding in encodings_to_try:
        try:
            file_bytes.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    
    # If all fail, return the most common one
    return 'utf-8'

def read_file_with_encoding(file_bytes):
    """Read file with automatic encoding detection"""
    # Try common encodings
    encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252', 'cp1250']
    
    for encoding in encodings:
        try:
            content = file_bytes.decode(encoding)
            print(f"✅ Successfully decoded with {encoding} encoding")
            return content, encoding
        except UnicodeDecodeError as e:
            print(f"⚠️ Failed to decode with {encoding}: {e}")
            continue
    
    # If all fail, try with error replacement
    try:
        content = file_bytes.decode('utf-8', errors='replace')
        print("⚠️ Used UTF-8 with error replacement")
        return content, 'utf-8'
    except Exception as e:
        raise ValueError(f"Cannot decode file: {str(e)}")

def process_excel_file(file_bytes, filename):
    """Process Excel file without pandas"""
    try:
        # Check if it's actually an Excel file by trying to read as text first
        try:
            content, encoding = read_file_with_encoding(file_bytes)
            # If we can read it as text, it's probably CSV mislabeled as Excel
            return process_csv_content(content, filename)
        except:
            pass
        
        # If we get here, it's a real Excel file
        # We'll convert it using openpyxl if available, otherwise show error
        try:
            import openpyxl
            from io import BytesIO
            
            # Read Excel file
            wb = openpyxl.load_workbook(BytesIO(file_bytes), read_only=True)
            ws = wb.active
            
            # Convert to CSV
            csv_output = []
            for row in ws.iter_rows(values_only=True):
                if any(cell is not None for cell in row):
                    csv_output.append(','.join([str(cell) if cell is not None else '' for cell in row]))
            
            content = '\n'.join(csv_output)
            return process_csv_content(content, filename)
            
        except ImportError:
            return None, "Excel file support requires openpyxl. Please install with: pip install openpyxl"
        except Exception as e:
            return None, f"Error reading Excel file: {str(e)}"
            
    except Exception as e:
        return None, f"Error processing Excel file: {str(e)}"

def process_csv_content(content, filename):
    """Process CSV content"""
    lines = content.strip().split('\n')
    
    if not lines:
        return None, "Empty file"
    
    # Save to temporary file
    import tempfile
    import uuid
    
    temp_filename = f"temp_{uuid.uuid4().hex}.csv"
    temp_path = os.path.join(current_app.config['UPLOAD_FOLDER'], temp_filename)
    
    try:
        # Write with UTF-8 encoding
        with open(temp_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        # Clean headers
        success, msg = clean_csv_headers(temp_path)
        if not success:
            print(f"⚠️ Warning: Could not clean headers: {msg}")
        
        # Read and parse CSV
        with open(temp_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            # Clean fieldnames
            if reader.fieldnames:
                reader.fieldnames = [field.strip() for field in reader.fieldnames]
                print(f"📊 Cleaned fieldnames: {reader.fieldnames}")
            
            transactions = list(reader)
        
        # Remove temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)
        
        return transactions, None
        
    except Exception as e:
        # Clean up temp file
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except:
                pass
        return None, f"Error processing CSV: {str(e)}"

@reports_bp.route('/reports')
def reports():
    return render_template('reports.html')

@reports_bp.route('/api/get-allowed-apps')
def get_allowed_apps_api():
    try:
        apps = load_allowed_apps()
        return jsonify({
            'success': True,
            'apps': apps
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error loading allowed apps: {str(e)}'
        })

@reports_bp.route('/api/add-allowed-app', methods=['POST'])
def add_allowed_app_api():
    try:
        app_name = request.json.get('app_name', '').strip()
        if not app_name:
            return jsonify({'success': False, 'message': 'App name is required'})
        
        current_apps = load_allowed_apps()
        if app_name.lower() not in [app.lower() for app in current_apps]:
            current_apps.append(app_name)
            if save_allowed_apps(current_apps):
                return jsonify({
                    'success': True,
                    'message': f'App "{app_name}" added successfully'
                })
        
        return jsonify({
            'success': False,
            'message': 'Failed to add app'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error adding app: {str(e)}'
        })

@reports_bp.route('/api/remove-allowed-app', methods=['POST'])
def remove_allowed_app_api():
    try:
        app_name = request.json.get('app_name', '').strip()
        if not app_name:
            return jsonify({'success': False, 'message': 'App name is required'})
        
        current_apps = load_allowed_apps()
        updated_apps = [app for app in current_apps if app.lower() != app_name.lower()]
        
        if len(updated_apps) < len(current_apps):
            if save_allowed_apps(updated_apps):
                return jsonify({
                    'success': True,
                    'message': f'App "{app_name}" removed successfully'
                })
        
        return jsonify({
            'success': False,
            'message': 'App not found or failed to remove'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error removing app: {str(e)}'
        })

@reports_bp.route('/upload-text-data', methods=['POST'])
def upload_text_data():
    print("🔍 Text data upload endpoint called")
    
    clear_upload_progress()
    
    try:
        text_data = request.json.get('text_data', '')
        if not text_data:
            return jsonify({'success': False, 'message': 'No data provided'})
        
        print(f"📊 Text data received: {len(text_data)} characters")
        
        update_upload_progress("processing", 10, "Parsing text data...")
        
        transactions = parse_text_data(text_data)
        
        if not transactions:
            return jsonify({'success': False, 'message': 'No valid transactions found in the text data'})
        
        print(f"✅ Found {len(transactions)} valid transactions")
        
        update_upload_progress("processing", 50, "Checking for unknown apps...")
        
        allowed_apps = load_allowed_apps()
        print(f"📊 Allowed apps count: {len(allowed_apps)}")
        
        unknown_apps = set()
        unique_apps = set(t['App'] for t in transactions)
        
        for app in unique_apps:
            if app and app.lower() not in [a.lower() for a in allowed_apps]:
                unknown_apps.add(app)
                print(f"⚠️ Found unknown app: {app}")
        
        print(f"📊 Unknown apps found: {list(unknown_apps)}")
        
        update_upload_progress("processing", 80, "Saving transaction data...")
        
        filename = f"text_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['Number', 'App', 'Amount', 'Date'])
            writer.writeheader()
            writer.writerows(transactions)
        
        print(f"💾 Data saved to: {file_path}")
        
        response_data = {
            'success': True,
            'message': 'Data processed successfully',
            'filename': filename,
            'transactions_count': len(transactions),
            'unknown_apps_count': len(unknown_apps)
        }
        
        if unknown_apps:
            response_data['unknown_apps'] = list(unknown_apps)
            response_data['has_unknown_apps'] = True
            print(f"📤 Sending {len(unknown_apps)} unknown apps to frontend")
        else:
            response_data['has_unknown_apps'] = False
            print("✅ No unknown apps found")
        
        update_upload_progress("complete", 100, "Data processed successfully!", "success")
        
        print("🎉 Text data processing completed successfully")
        return jsonify(response_data)
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error processing text data: {error_details}")
        
        update_upload_progress("error", 100, f"Error processing data: {str(e)}", "error")
        
        return jsonify({
            'success': False, 
            'message': f'Error processing data: {str(e)}'
        })

@reports_bp.route('/generate-report', methods=['POST'])
def generate_report():
    clear_upload_progress()
    
    try:
        filename = request.json.get('filename', '')
        print(f"🔍 Generating report for file: {filename}")
        
        upload_folder = current_app.config['UPLOAD_FOLDER']
        data_folder = current_app.config['DATA_FOLDER']
        
        if not os.path.exists(data_folder):
            os.makedirs(data_folder)
            print(f"📁 Created data folder: {data_folder}")
        
        file_path = os.path.join(upload_folder, filename)
        
        if not os.path.exists(file_path):
            print(f"❌ File not found at {file_path}")
            return jsonify({'success': False, 'message': 'Transaction file not found'})
        
        update_upload_progress("generating", 10, "Starting report generation...")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            transactions = list(reader)
        
        print(f"📊 Generating report from file: {filename}")
        print(f"📊 Data rows: {len(transactions)}")
        
        if not transactions:
            print("❌ No data rows found in file")
            return jsonify({'success': False, 'message': 'No data found in file'})
        
        update_upload_progress("generating", 30, "Loading client assignments...")
        
        assigned_numbers = read_assigned_numbers()
        client_mapping = {item['Number']: item['Client'] for item in assigned_numbers}
        print(f"📊 Client mapping count: {len(client_mapping)}")
        
        if not client_mapping:
            print("⚠️ No client assignments found - all transactions will be unmatched")
        
        update_upload_progress("generating", 40, "Loading allowed apps...")
        
        allowed_apps = load_allowed_apps()
        print(f"📊 Allowed apps count: {len(allowed_apps)}")
        
        update_upload_progress("generating", 50, "Processing transactions...")
        
        processed_transactions = []
        matched_transactions = 0
        unmatched_transactions = 0
        app_usage = {}
        excluded_transactions = 0
        
        # Track unallowed apps usage per client and date
        unallowed_usage = {}
        
        total_rows = len(transactions)
        
        for index, transaction in enumerate(transactions):
            try:
                # Clean column names by stripping whitespace
                cleaned_transaction = {k.strip(): v for k, v in transaction.items()}
                
                number = cleaned_transaction.get('Number', '')
                amount = cleaned_transaction.get('Amount', '0')
                date = cleaned_transaction.get('Date', '')
                app_value = cleaned_transaction.get('App', 'unknown')
                
                # Skip if essential data is missing
                if not number or not amount or not date:
                    continue
                
                # Convert amount to float
                try:
                    amount_float = float(amount)
                except ValueError:
                    print(f"⚠️ Invalid amount '{amount}' for number {number}")
                    continue
                
                client = client_mapping.get(number, 'Numbers WithoutClient')
                
                # Check if app is allowed (case-insensitive)
                is_allowed = app_value.lower() in [app.lower() for app in allowed_apps]
                
                if not is_allowed:
                    print(f"🚫 Found unallowed app: {app_value} for client {client}")
                    excluded_transactions += 1
                    
                    # Track unallowed usage
                    if client not in unallowed_usage:
                        unallowed_usage[client] = {}
                    if date not in unallowed_usage[client]:
                        unallowed_usage[client][date] = 0
                    unallowed_usage[client][date] += amount_float
                    
                    # Don't add to processed transactions for the main report
                    continue
                
                # If app is allowed, process as normal
                if client not in app_usage:
                    app_usage[client] = {}
                if app_value not in app_usage[client]:
                    app_usage[client][app_value] = 0
                app_usage[client][app_value] += amount_float
                
                processed_transactions.append({
                    'Client': client,
                    'Number': number,
                    'Amount': amount_float,
                    'Date': date,
                    'App': app_value,
                    'IsAllowed': True
                })
                
                if client != 'Numbers WithoutClient':
                    matched_transactions += 1
                else:
                    unmatched_transactions += 1
                    
                if total_rows > 1000 and index % 100 == 0:
                    progress = 50 + (index / total_rows * 30)
                    update_upload_progress("generating", progress, f"Processing transactions... ({index}/{total_rows})")
                    
            except Exception as e:
                print(f"❌ Error processing transaction row {index}: {e}")
                continue
        
        print(f"✅ Total valid transactions: {len(processed_transactions)}")
        print(f"🚫 Excluded transactions (unallowed apps): {excluded_transactions}")
        print(f"✅ Matched transactions: {matched_transactions}")
        print(f"❌ Unmatched transactions: {unmatched_transactions}")
        print(f"📊 Unallowed apps found for {len(unallowed_usage)} clients")
        
        if not processed_transactions and not unallowed_usage:
            update_upload_progress("error", 100, "No valid transactions found after processing", "error")
            return jsonify({'success': False, 'message': 'No valid transactions found after processing'})
        
        update_upload_progress("generating", 80, "Creating pivot table...")
        
        pivot_data = {}
        unallowed_pivot_data = {}
        clients_set = set()
        dates_set = set()
        
        # Process allowed transactions
        for transaction in processed_transactions:
            client = transaction['Client']
            date = transaction['Date']
            amount = transaction['Amount']
            
            clients_set.add(client)
            dates_set.add(date)
            
            if client not in pivot_data:
                pivot_data[client] = {}
            
            if date not in pivot_data[client]:
                pivot_data[client][date] = 0
            
            pivot_data[client][date] += amount
        
        # Process unallowed transactions
        for client in unallowed_usage:
            clients_set.add(client)
            if client not in unallowed_pivot_data:
                unallowed_pivot_data[client] = {}
            
            for date, amount in unallowed_usage[client].items():
                dates_set.add(date)
                if date not in unallowed_pivot_data[client]:
                    unallowed_pivot_data[client][date] = 0
                unallowed_pivot_data[client][date] += amount
        
        dates_list = sorted(list(dates_set))
        clients_list = sorted(list(clients_set))
        
        # Calculate totals for allowed transactions
        allowed_column_totals = {date: 0 for date in dates_list}
        allowed_row_totals = {client: 0 for client in clients_list}
        
        for client in clients_list:
            for date in dates_list:
                amount = pivot_data.get(client, {}).get(date, 0)
                allowed_column_totals[date] += amount
                allowed_row_totals[client] += amount
        
        # Calculate totals for unallowed transactions
        unallowed_column_totals = {date: 0 for date in dates_list}
        unallowed_row_totals = {client: 0 for client in clients_list}
        
        for client in clients_list:
            for date in dates_list:
                amount = unallowed_pivot_data.get(client, {}).get(date, 0)
                unallowed_column_totals[date] += amount
                unallowed_row_totals[client] += amount
        
        allowed_grand_total = sum(allowed_column_totals.values())
        unallowed_grand_total = sum(unallowed_column_totals.values())
        grand_total = allowed_grand_total + unallowed_grand_total
        
        update_upload_progress("generating", 90, "Generating report file...")
        
        report_filename = f"client_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        report_path = os.path.join(data_folder, report_filename)
        
        with open(report_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Create header
            header = ['Client'] + dates_list + ['Total']
            writer.writerow(header)
            
            # Write data rows - only show allowed totals for each client
            for client in clients_list:
                row = [client]
                
                # Add allowed amounts for each date
                for date in dates_list:
                    amount = pivot_data.get(client, {}).get(date, 0)
                    row.append(round(amount, 2))
                
                # Add total allowed for this client
                row.append(round(allowed_row_totals[client], 2))
                
                writer.writerow(row)
            
            # Write UnAllowed totals row
            unallowed_totals_row = ['UnAllowed Total']
            
            # Add unallowed amounts for each date
            for date in dates_list:
                unallowed_totals_row.append(round(unallowed_column_totals[date], 2))
            
            # Add grand total for unallowed
            unallowed_totals_row.append(round(unallowed_grand_total, 2))
            
            writer.writerow(unallowed_totals_row)
            
            # Write Grand Total row (bold/highlighted in frontend)
            grand_total_row = ['Grand Total']
            
            # Add combined totals for each date (allowed + unallowed)
            for date in dates_list:
                combined = allowed_column_totals[date] + unallowed_column_totals[date]
                grand_total_row.append(round(combined, 2))
            
            # Add combined grand total
            grand_total_row.append(round(grand_total, 2))
            
            writer.writerow(grand_total_row)
        
        print(f"💾 Report saved to DATA folder: {report_path}")
        
        update_upload_progress("generating", 95, "Preparing data for display...")
        
        # Prepare data for frontend display
        headers = ['Client'] + dates_list + ['Total']
        rows_data = []
        
        # Add client rows
        for client in clients_list:
            row_values = [client]
            
            # Add allowed amounts for each date
            for date in dates_list:
                amount = pivot_data.get(client, {}).get(date, 0)
                row_values.append(round(amount, 2))
            
            # Add total allowed for this client
            row_values.append(round(allowed_row_totals[client], 2))
            
            rows_data.append(row_values)
        
        # Add UnAllowed Total row
        unallowed_totals_row = ['UnAllowed Total']
        for date in dates_list:
            unallowed_totals_row.append(round(unallowed_column_totals[date], 2))
        unallowed_totals_row.append(round(unallowed_grand_total, 2))
        rows_data.append(unallowed_totals_row)
        
        # Add Grand Total row with special formatting marker
        grand_total_row = ['Grand Total']
        for date in dates_list:
            combined = allowed_column_totals[date] + unallowed_column_totals[date]
            grand_total_row.append(round(combined, 2))
        grand_total_row.append(round(grand_total, 2))
        rows_data.append(grand_total_row)
        
        summary_info = [
            f"Report generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Total allowed transactions: {len(processed_transactions)}",
            f"Total unallowed transactions: {excluded_transactions}",
            f"Matched with clients: {matched_transactions}",
            f"Unmatched numbers: {unmatched_transactions}",
            f"Total clients in report: {len(clients_list)}",
            f"Date range in report: {len(dates_list)} days",
            f"Allowed apps count: {len(allowed_apps)}",
            f"Total allowed amount: ${round(allowed_grand_total, 2)}",
            f"Total unallowed amount: ${round(unallowed_grand_total, 2)}",
            f"Grand total (allowed + unallowed): ${round(grand_total, 2)}"
        ]
        
        # Get list of unallowed apps found
        unallowed_apps_found = set()
        for transaction in transactions:
            app_value = transaction.get('App', 'unknown').strip()
            if app_value and app_value.lower() not in [app.lower() for app in allowed_apps]:
                unallowed_apps_found.add(app_value)
        
        if unallowed_apps_found:
            summary_info.append(f"Unallowed apps found: {', '.join(sorted(unallowed_apps_found))}")
        
        report_data = {
            'filename': filename,
            'report_file': report_filename,
            'headers': headers,
            'rows': rows_data,
            'summary_info': summary_info,
            'total_clients': len(clients_list),
            'total_dates': len(dates_list),
            'total_allowed_transactions': len(processed_transactions),
            'total_unallowed_transactions': excluded_transactions,
            'matched_transactions': matched_transactions,
            'unmatched_transactions': unmatched_transactions,
            'allowed_grand_total': round(allowed_grand_total, 2),
            'unallowed_grand_total': round(unallowed_grand_total, 2),
            'grand_total': round(grand_total, 2),
            'pivot_data': pivot_data,
            'unallowed_pivot_data': unallowed_pivot_data,
            'app_usage': app_usage,
            'allowed_apps_count': len(allowed_apps),
            'has_app_data': bool(app_usage),
            'has_unallowed_data': bool(unallowed_usage),
            'unallowed_apps_found': list(unallowed_apps_found) if unallowed_apps_found else [],
            # Add marker for frontend to identify Grand Total row
            'grand_total_row_index': len(rows_data) - 1  # Last row is Grand Total
        }
        
        update_upload_progress("complete", 100, "Report generated successfully!", "success")
        
        print("🎉 Report generation completed successfully")
        print(f"💰 Allowed total: ${allowed_grand_total}")
        print(f"🚫 Unallowed total: ${unallowed_grand_total}")
        print(f"💰💰 Grand total: ${grand_total}")
        
        return jsonify({
            'success': True,
            'message': 'Report generated successfully',
            'data': report_data
        })
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error generating report: {error_details}")
        
        update_upload_progress("error", 100, f"Error generating report: {str(e)}", "error")
        
        return jsonify({'success': False, 'message': f'Error generating report: {str(e)}'})

@reports_bp.route('/download-report/<filename>')
def download_report(filename):
    try:
        data_folder = current_app.config['DATA_FOLDER']
        file_path = os.path.join(data_folder, filename)
        
        if not os.path.exists(file_path):
            return jsonify({'success': False, 'message': 'Report file not found'})
        
        return send_file(file_path, as_attachment=True, download_name=filename)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error downloading report: {str(e)}'})

@reports_bp.route('/api/sample-text-data')
def sample_text_data():
    sample_data = """50492011402	tiktok	2	2025-11-23 0:00:00
50492012659	tiktok	1	2025-11-18 0:00:00
50492017092	facebook	1	2025-11-16 0:00:00
50492017576	whatsapp	1	2025-11-20 0:00:00
50492018815	samsung	1	2025-11-22 0:00:00
50492019980	tiktok	2	2025-11-21 0:00:00
50492024693	apple	1	2025-11-24 0:00:00
50492024693	apple	1	2025-11-26 0:00:00
50492024906	tiktok	1	2025-11-22 0:00:00
50492025312	shein	2	2025-11-20 0:00:00
50492025583	docusign	2	2025-11-17 0:00:00
50492025583	unknown	1	2025-11-17 0:00:00
50492025707	apple	1	2025-11-17 0:00:00
50492025707	western union	1	2025-11-26 0:00:00
50492025715	google	1	2025-11-20 0:00:00
50492026101	tiktok	1	2025-11-17 0:00:00
50492026221	tiktok	2	2025-11-18 0:00:00
50492027365	facebook	2	2025-11-23 0:00:00
50492029212	tiktok	1	2025-11-25 0:00:00
50492030548	unknown	1	2025-11-18 0:00:00
50492030548	unknown	5	2025-11-21 0:00:00
50492033163	tiktok	1	2025-11-18 0:00:00"""
    
    return jsonify({
        'success': True,
        'sample_data': sample_data
    })

@reports_bp.route('/api/get-saved-reports')
def get_saved_reports():
    try:
        data_folder = current_app.config['DATA_FOLDER']
        reports = []
        
        if os.path.exists(data_folder):
            for filename in os.listdir(data_folder):
                if filename.startswith('client_report_') and filename.endswith('.csv'):
                    file_path = os.path.join(data_folder, filename)
                    stat = os.stat(file_path)
                    reports.append({
                        'filename': filename,
                        'created_at': datetime.fromtimestamp(stat.st_ctime).isoformat(),
                        'size': f"{stat.st_size / 1024:.1f} KB"
                    })
        
        # Sort by creation time (newest first)
        reports.sort(key=lambda x: x['created_at'], reverse=True)
        
        return jsonify({
            'success': True,
            'reports': reports
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error loading reports: {str(e)}'
        })

@reports_bp.route('/api/load-report-file', methods=['POST'])
def load_report_file():
    try:
        filename = request.json.get('filename', '')
        data_folder = current_app.config['DATA_FOLDER']
        file_path = os.path.join(data_folder, filename)
        
        if not os.path.exists(file_path):
            return jsonify({'success': False, 'message': 'Report file not found'})
        
        with open(file_path, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            rows = list(reader)
        
        if len(rows) < 2:
            return jsonify({'success': False, 'message': 'Invalid report file'})
        
        headers = rows[0]
        data_rows = rows[1:]
        
        return jsonify({
            'success': True,
            'data': {
                'headers': headers,
                'rows': data_rows
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error loading report file: {str(e)}'
        })

@reports_bp.route('/api/upload-saved-report', methods=['POST'])
def upload_saved_report():
    try:
        if 'report_file' not in request.files:
            return jsonify({'success': False, 'message': 'No file provided'})
        
        file = request.files['report_file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        if not file.filename.lower().endswith('.csv'):
            return jsonify({'success': False, 'message': 'Only CSV files are allowed'})
        
        # Read and parse the CSV file
        stream = io.StringIO(file.stream.read().decode("UTF8"), newline=None)
        reader = csv.reader(stream)
        rows = list(reader)
        
        if len(rows) < 2:
            return jsonify({'success': False, 'message': 'Invalid CSV file'})
        
        headers = rows[0]
        data_rows = rows[1:]
        
        return jsonify({
            'success': True,
            'data': {
                'headers': headers,
                'rows': data_rows
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error uploading report: {str(e)}'
        })

@reports_bp.route('/api/upload-progress')
def get_upload_progress():
    try:
        progress_path = get_progress_file_path()
        if os.path.exists(progress_path):
            with open(progress_path, 'r') as f:
                progress_data = json.load(f)
            return jsonify({
                'success': True,
                'progress': progress_data
            })
        else:
            return jsonify({
                'success': True,
                'progress': {
                    'stage': 'waiting',
                    'percentage': 0,
                    'message': 'Waiting to start...',
                    'status': 'waiting'
                }
            })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error getting progress: {str(e)}'
        })

@reports_bp.route('/upload-report-data', methods=['POST'])
def upload_report_data():
    """Handle file upload for transaction data"""
    clear_upload_progress()
    
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file provided'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        update_upload_progress("processing", 10, "Reading file...")
        
        # Save uploaded file
        filename = f"uploaded_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        # Read file bytes
        file_bytes = file.read()
        
        # Check if file is empty
        if not file_bytes:
            update_upload_progress("error", 100, "Empty file", "error")
            return jsonify({'success': False, 'message': 'File is empty'})
        
        # Try to detect and decode file
        try:
            content, encoding = read_file_with_encoding(file_bytes)
        except Exception as e:
            update_upload_progress("error", 100, "Encoding error", "error")
            return jsonify({'success': False, 'message': f'Cannot read file encoding: {str(e)}'})
        
        # Check if this looks like tab-separated text data (no headers, tab-separated)
        lines = content.strip().split('\n')
        
        if not lines:
            update_upload_progress("error", 100, "Empty file", "error")
            return jsonify({'success': False, 'message': 'File is empty'})
        
        # Detect format: if first line doesn't look like CSV headers (Number,App,Amount,Date)
        # and contains tabs, treat it as text data
        first_line_lower = lines[0].lower().strip()
        is_tab_separated = '\t' in lines[0] and not any(
            header in first_line_lower for header in ['number', 'app', 'amount', 'date']
        )
        
        if is_tab_separated:
            print("📋 Detected tab-separated text data format")
            update_upload_progress("processing", 30, "Parsing text data...")
            
            # Parse the text data using your existing function
            transactions = parse_text_data(content)
            
            if not transactions:
                update_upload_progress("error", 100, "No valid transactions found", "error")
                return jsonify({'success': False, 'message': 'No valid transactions found in the text data'})
            
            # Save as CSV with proper headers
            with open(file_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=['Number', 'App', 'Amount', 'Date'])
                writer.writeheader()
                writer.writerows(transactions)
                
        else:
            # It's a proper CSV/Excel file
            if file.filename.lower().endswith('.csv'):
                # Save the CSV file with UTF-8 encoding
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                
                # Clean CSV headers (remove extra spaces)
                success, msg = clean_csv_headers(file_path)
                if not success:
                    print(f"⚠️ Warning: Could not clean headers: {msg}")
                
                # Read and validate the CSV
                with open(file_path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    
                    # Clean fieldnames by stripping whitespace
                    if reader.fieldnames:
                        reader.fieldnames = [field.strip() for field in reader.fieldnames]
                        print(f"📊 Cleaned fieldnames: {reader.fieldnames}")
                    
                    transactions = list(reader)
                
                if not transactions:
                    update_upload_progress("error", 100, "No data found", "error")
                    return jsonify({'success': False, 'message': 'No data found in file'})
                
                # Validate required columns
                required_columns = ['Number', 'App', 'Amount', 'Date']
                actual_columns = list(transactions[0].keys()) if transactions else []
                
                print(f"📊 Required columns: {required_columns}")
                print(f"📊 Actual columns: {actual_columns}")
                
                missing_columns = [col for col in required_columns if col not in actual_columns]
                if missing_columns:
                    update_upload_progress("error", 100, "Invalid columns", "error")
                    return jsonify({
                        'success': False, 
                        'message': f'File must contain columns: {", ".join(required_columns)}. Missing: {", ".join(missing_columns)}. Found: {", ".join(actual_columns)}'
                    })
            
            else:
                # For Excel files, show error message
                update_upload_progress("error", 100, "Excel not supported", "error")
                return jsonify({
                    'success': False, 
                    'message': 'Excel files require openpyxl. Please save as CSV file or install openpyxl: pip install openpyxl'
                })
        
        print(f"✅ Found {len(transactions)} transactions in file")
        
        update_upload_progress("processing", 50, "Checking for unknown apps...")
        
        allowed_apps = load_allowed_apps()
        unknown_apps = set()
        unique_apps = set(t.get('App', '') for t in transactions if t.get('App'))
        
        for app in unique_apps:
            if app and app.lower() not in [a.lower() for a in allowed_apps]:
                unknown_apps.add(app)
        
        print(f"📊 Unknown apps found: {list(unknown_apps)}")
        
        update_upload_progress("complete", 100, "File processed successfully!", "success")
        
        response_data = {
            'success': True,
            'message': 'File uploaded successfully',
            'filename': filename,
            'transactions_count': len(transactions),
            'unknown_apps_count': len(unknown_apps)
        }
        
        if unknown_apps:
            response_data['unknown_apps'] = list(unknown_apps)
            response_data['has_unknown_apps'] = True
        
        return jsonify(response_data)
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error processing file: {error_details}")
        
        update_upload_progress("error", 100, f"Error processing file: {str(e)}", "error")
        
        return jsonify({
            'success': False, 
            'message': f'Error processing file: {str(e)}'
        })

@reports_bp.route('/api/debug-csv', methods=['POST'])
def debug_csv():
    """Debug endpoint to check CSV parsing"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'})
        
        # Read file bytes
        file_bytes = file.read()
        
        if not file_bytes:
            return jsonify({'error': 'Empty file'})
        
        # Try to decode with different encodings
        encodings = ['utf-8-sig', 'utf-8', 'latin-1', 'iso-8859-1', 'cp1252']
        decoded_content = None
        used_encoding = None
        
        for encoding in encodings:
            try:
                decoded_content = file_bytes.decode(encoding)
                used_encoding = encoding
                break
            except UnicodeDecodeError:
                continue
        
        if not decoded_content:
            # Try with error replacement
            try:
                decoded_content = file_bytes.decode('utf-8', errors='replace')
                used_encoding = 'utf-8 (with replacement)'
            except:
                return jsonify({'error': 'Cannot decode file with any encoding'})
        
        lines = decoded_content.strip().split('\n')
        
        result = {
            'encoding': used_encoding,
            'first_line': lines[0] if lines else '',
            'first_line_stripped': lines[0].strip() if lines else '',
            'headers': lines[0].split(',') if lines else [],
            'headers_stripped': [h.strip() for h in lines[0].split(',')] if lines else [],
            'line_count': len(lines),
            'file_size_bytes': len(file_bytes)
        }
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)})

@reports_bp.route('/api/fix-file-encoding', methods=['POST'])
def fix_file_encoding_api():
    """Fix file encoding and return cleaned content"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file provided'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Read file bytes
        file_bytes = file.read()
        
        if not file_bytes:
            return jsonify({'success': False, 'message': 'Empty file'})
        
        # Try to decode
        content, encoding = read_file_with_encoding(file_bytes)
        
        # Clean content (remove BOM if present)
        if content.startswith('\ufeff'):
            content = content[1:]
        
        # Fix common encoding issues
        content = content.replace('\r\n', '\n').replace('\r', '\n')
        
        # Remove null bytes
        content = content.replace('\x00', '')
        
        return jsonify({
            'success': True,
            'content': content,
            'encoding': encoding,
            'line_count': len(content.split('\n'))
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error fixing encoding: {str(e)}'
        })
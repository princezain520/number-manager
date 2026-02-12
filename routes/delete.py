# routes/delete.py
from flask import Blueprint, render_template, request, jsonify, send_file
import os
import csv
from datetime import datetime
from utils.database import read_assigned_numbers, write_assigned_numbers, read_unassigned_numbers, write_unassigned_numbers, allowed_file, clean_phone_number
from flask import current_app

delete_bp = Blueprint('delete', __name__)

def get_deletion_log_file():
    return os.path.join(current_app.config['UPLOAD_FOLDER'], 'deletion_log.csv')

def ensure_deletion_log_file():
    file_path = get_deletion_log_file()
    if not os.path.exists(file_path):
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Number', 'DeletedFrom', 'DeletedAt'])
    return file_path

def log_deletion(number, client_name):
    file_path = ensure_deletion_log_file()
    try:
        with open(file_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([
                number,
                client_name,
                datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ])
        return True
    except Exception as e:
        print(f"Error logging deletion: {e}")
        return False

@delete_bp.route('/delete-numbers', methods=['GET', 'POST'])
def delete_numbers():
    if request.method == 'POST':
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file selected'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'}), 400
        
        if file and allowed_file(file.filename):
            try:
                file_extension = file.filename.lower().split('.')[-1]
                
                numbers_to_delete = []
                
                if file_extension in ['xlsx', 'xls']:
                    return jsonify({
                        'success': False, 
                        'message': 'Excel file processing not available without pandas. Please use CSV or text files.'
                    }), 400
                elif file_extension == 'csv':
                    # Read CSV file without pandas
                    content = file.read().decode('utf-8').splitlines()
                    reader = csv.DictReader(content)
                    
                    # Auto-detect number column
                    number_column = None
                    if reader.fieldnames:
                        for col in reader.fieldnames:
                            col_lower = str(col).lower()
                            if 'number' in col_lower or 'phone' in col_lower or 'num' in col_lower:
                                number_column = col
                                break
                        
                        if not number_column and len(reader.fieldnames) > 0:
                            number_column = reader.fieldnames[0]
                    
                    if not number_column:
                        return jsonify({
                            'success': False, 
                            'message': f'Could not find Number column. Available columns: {reader.fieldnames}'
                        }), 400
                    
                    # Process rows
                    for row in reader:
                        try:
                            number_value = row[number_column]
                            if not number_value or str(number_value).strip() == '':
                                continue
                                
                            clean_number = clean_phone_number(number_value)
                            if clean_number:
                                numbers_to_delete.append(clean_number)
                        except Exception:
                            continue
                else:
                    # Text file
                    content = file.read().decode('utf-8')
                    numbers = [line.strip() for line in content.split('\n') if line.strip()]
                    for number in numbers:
                        clean_number = clean_phone_number(number)
                        if clean_number:
                            numbers_to_delete.append(clean_number)
                
                if not numbers_to_delete:
                    return jsonify({'success': False, 'message': 'No valid numbers found in the file'}), 400
                
                deletion_results = []
                total_deleted = 0
                
                assigned_numbers = read_assigned_numbers()
                updated_assigned = []
                
                for item in assigned_numbers:
                    if item['Number'] in numbers_to_delete:
                        log_deletion(item['Number'], item['Client'])
                        deletion_results.append({
                            'client': item['Client'],
                            'number': item['Number']
                        })
                        total_deleted += 1
                    else:
                        updated_assigned.append(item)
                
                unassigned_numbers = read_unassigned_numbers()
                updated_unassigned = [item for item in unassigned_numbers if item['Number'] not in numbers_to_delete]
                unassigned_deleted = len(unassigned_numbers) - len(updated_unassigned)
                
                write_assigned_numbers(updated_assigned)
                write_unassigned_numbers(updated_unassigned)
                
                deletion_report_filename = f"deletion_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
                deletion_report_path = os.path.join(current_app.config['EXPORT_FOLDER'], deletion_report_filename)
                
                deletion_log = []
                with open(get_deletion_log_file(), 'r', newline='', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        if row['Number'] in numbers_to_delete:
                            deletion_log.append(row)
                
                with open(deletion_report_path, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow(['Number', 'DeletedFrom', 'DeletedAt'])
                    for log_entry in deletion_log:
                        writer.writerow([log_entry['Number'], log_entry['DeletedFrom'], log_entry['DeletedAt']])
                
                return jsonify({
                    'success': True,
                    'message': f'Successfully processed deletion. Removed {total_deleted} numbers from clients and {unassigned_deleted} from unassigned.',
                    'details': {
                        'total_numbers_processed': len(numbers_to_delete),
                        'deleted_from_clients': total_deleted,
                        'deleted_from_unassigned': unassigned_deleted,
                        'clients_affected': len(deletion_results),
                        'deletion_report': deletion_report_filename
                    },
                    'clients_affected': deletion_results
                }), 200
                
            except Exception as e:
                return jsonify({
                    'success': False, 
                    'message': f'Error processing file: {str(e)}'
                }), 500
        
        return jsonify({'success': False, 'message': 'Please upload a CSV or text file'}), 400
    
    return render_template('delete_numbers.html')

@delete_bp.route('/api/delete-multiple-numbers', methods=['POST'])
def delete_multiple_numbers():
    try:
        # Get the text area content
        if not request.is_json:
            return jsonify({'success': False, 'message': 'Content-Type must be application/json'}), 400
            
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'No JSON data provided'}), 400
            
        numbers_text = data.get('numbers', '').strip()
        
        if not numbers_text:
            return jsonify({'success': False, 'message': 'No numbers provided'}), 400
        
        # Split by newline, comma, or space
        numbers_list = []
        lines = numbers_text.split('\n')
        for line in lines:
            line = line.strip()
            if line:
                # Also split by comma if present
                if ',' in line:
                    numbers = [n.strip() for n in line.split(',') if n.strip()]
                    numbers_list.extend(numbers)
                else:
                    numbers_list.append(line)
        
        if not numbers_list:
            return jsonify({'success': False, 'message': 'No valid numbers found'}), 400
        
        # Clean and validate numbers
        clean_numbers = []
        invalid_numbers = []
        
        for number in numbers_list:
            clean_number = clean_phone_number(number)
            if clean_number:
                clean_numbers.append(clean_number)
            else:
                invalid_numbers.append(number)
        
        if not clean_numbers:
            return jsonify({
                'success': False, 
                'message': 'No valid phone numbers found',
                'invalid_numbers': invalid_numbers
            }), 400
        
        deletion_results = []
        total_deleted = 0
        clients_affected = set()
        
        assigned_numbers = read_assigned_numbers()
        updated_assigned = []
        
        for item in assigned_numbers:
            if item['Number'] in clean_numbers:
                log_deletion(item['Number'], item['Client'])
                deletion_results.append({
                    'client': item['Client'],
                    'number': item['Number']
                })
                total_deleted += 1
                clients_affected.add(item['Client'])
            else:
                updated_assigned.append(item)
        
        unassigned_numbers = read_unassigned_numbers()
        updated_unassigned = [item for item in unassigned_numbers if item['Number'] not in clean_numbers]
        unassigned_deleted = len(unassigned_numbers) - len(updated_unassigned)
        
        write_assigned_numbers(updated_assigned)
        write_unassigned_numbers(updated_unassigned)
        
        # Create deletion report
        deletion_report_filename = f"deletion_report_text_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        deletion_report_path = os.path.join(current_app.config['EXPORT_FOLDER'], deletion_report_filename)
        
        deletion_log = []
        try:
            with open(get_deletion_log_file(), 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row['Number'] in clean_numbers:
                        deletion_log.append(row)
        except:
            pass
        
        with open(deletion_report_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Number', 'DeletedFrom', 'DeletedAt'])
            for log_entry in deletion_log:
                writer.writerow([log_entry['Number'], log_entry['DeletedFrom'], log_entry['DeletedAt']])
        
        return jsonify({
            'success': True,
            'message': f'Successfully deleted {total_deleted} numbers from {len(clients_affected)} clients and {unassigned_deleted} from unassigned.',
            'details': {
                'total_numbers_input': len(numbers_list),
                'valid_numbers_found': len(clean_numbers),
                'invalid_numbers': invalid_numbers,
                'deleted_from_clients': total_deleted,
                'deleted_from_unassigned': unassigned_deleted,
                'clients_affected': list(clients_affected),
                'deletion_report': deletion_report_filename
            },
            'clients_affected': deletion_results
        }), 200
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error deleting numbers: {str(e)}'}), 500

@delete_bp.route('/download-deletion-report/<filename>')
def download_deletion_report(filename):
    try:
        file_path = os.path.join(current_app.config['EXPORT_FOLDER'], filename)
        if not os.path.exists(file_path):
            return jsonify({'success': False, 'message': 'Report file not found'}), 404
        return send_file(file_path, as_attachment=True, download_name=filename)
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error downloading report: {str(e)}'}), 500
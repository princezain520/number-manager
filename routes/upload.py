# routes/upload.py
from flask import Blueprint, render_template, request, jsonify
import csv
from utils.database import (
    read_unassigned_numbers, 
    write_unassigned_numbers, 
    read_assigned_numbers,
    write_assigned_numbers,
    clean_phone_number, 
    detect_range_from_number, 
    allowed_file,
    process_local_number,
    add_numbers_to_unassigned
)
from datetime import datetime

# Define the Blueprint FIRST
upload_bp = Blueprint('upload', __name__)

def read_csv_file(file):
    """Read CSV file and return rows as list of dictionaries"""
    content = file.read().decode('utf-8').splitlines()
    reader = csv.DictReader(content)
    return list(reader)

def read_text_file(file):
    """Read text file and return list of numbers with optional project information"""
    content = file.read().decode('utf-8')
    rows = []
    
    for line_num, line in enumerate(content.split('\n'), 1):
        line = line.strip()
        if not line:
            continue
            
        # Check if line contains tab separator (for number\tproject format)
        if '\t' in line:
            parts = line.split('\t')
            if len(parts) >= 2:
                number = parts[0].strip()
                project = parts[1].strip()
                rows.append({'Number': number, 'Project': project})
            elif len(parts) == 1:
                rows.append({'Number': parts[0].strip()})
        
        # Check for space separator (for number project format)
        elif ' ' in line and not line.startswith(' '):
            parts = line.split(' ', 1)
            if len(parts) >= 2:
                number = parts[0].strip()
                project = parts[1].strip()
                rows.append({'Number': number, 'Project': project})
            elif len(parts) == 1:
                rows.append({'Number': parts[0].strip()})
        
        # Check for comma separator
        elif ',' in line:
            parts = line.split(',', 1)
            if len(parts) >= 2:
                number = parts[0].strip()
                project = parts[1].strip()
                rows.append({'Number': number, 'Project': project})
            elif len(parts) == 1:
                rows.append({'Number': parts[0].strip()})
        
        # Single number per line (no project)
        else:
            rows.append({'Number': line})
    
    print(f"Parsed {len(rows)} rows from text file")
    for i, row in enumerate(rows[:5]):  # Show first 5 rows for debugging
        print(f"Row {i+1}: {row}")
    
    return rows

@upload_bp.route('/upload-main', methods=['GET', 'POST'])
def upload_main_numbers():
    if request.method == 'POST':
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file selected'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        if file and allowed_file(file.filename):
            try:
                file_extension = file.filename.lower().split('.')[-1]
                
                if file_extension in ['xlsx', 'xls']:
                    return jsonify({
                        'success': False, 
                        'message': 'Excel file processing not available without pandas. Please use CSV or text files.'
                    })
                elif file_extension == 'csv':
                    rows = read_csv_file(file)
                    print(f"Uploaded CSV file columns: {list(rows[0].keys()) if rows else []}")
                    print(f"File rows: {len(rows)}")
                else:
                    # For text files
                    rows = read_text_file(file)
                    print(f"Parsed {len(rows)} rows from text file")
                
                if not rows:
                    return jsonify({'success': False, 'message': 'No data found in the file'})
                
                # For text files that return list of dicts with Number and possibly Project
                if isinstance(rows[0], dict):
                    # Auto-detect column names - more flexible detection
                    column_mapping = {}
                    for col in rows[0].keys():
                        col_lower = str(col).lower().strip()
                        print(f"Checking column: '{col}' -> '{col_lower}'")
                        
                        if any(keyword in col_lower for keyword in ['number', 'phone', 'num', 'mobile']):
                            column_mapping['Number'] = col
                        elif any(keyword in col_lower for keyword in ['project', 'range', 'type', 'category', 'operator']):
                            column_mapping['Project'] = col
                        elif any(keyword in col_lower for keyword in ['client', 'customer', 'name']):
                            column_mapping['Client'] = col
                    
                    # If we couldn't find Number column, try to use first column
                    if 'Number' not in column_mapping and rows:
                        column_mapping['Number'] = list(rows[0].keys())[0]
                        print(f"Using first column as Number: {list(rows[0].keys())[0]}")
                else:
                    # Legacy format: list of strings
                    rows = [{'Number': num} for num in rows]
                    column_mapping = {'Number': 'Number'}
                
                print(f"Final column mapping: {column_mapping}")
                
                # Check if we have a valid Number column
                if 'Number' not in column_mapping:
                    return jsonify({
                        'success': False, 
                        'message': f'Could not find Number column. Available columns: {list(rows[0].keys()) if rows else []}'
                    })
                
                # Convert to list of dictionaries
                new_data = []
                today_str = datetime.now().strftime('%Y-%m-%d')
                range_stats = {}  # Track ranges for reporting
                
                for row in rows:
                    try:
                        # Get number value
                        number_value = row[column_mapping['Number']]
                        
                        # Skip if number is empty
                        if not number_value or str(number_value).strip() == '':
                            continue
                            
                        # Clean and process the number
                        clean_number = clean_phone_number(number_value)
                        if not clean_number:
                            continue
                        
                        # Determine the project/range
                        detected_range = None
                        
                        # Case 1: If Project column exists and has value, use it
                        if 'Project' in column_mapping and column_mapping['Project'] in row:
                            project_value = row[column_mapping['Project']]
                            if project_value and str(project_value).strip() != '':
                                detected_range = str(project_value).strip()
                                print(f"Using provided project: {detected_range} for number: {clean_number}")
                        
                        # Case 2: If Client column exists, this might be client assignments
                        if 'Client' in column_mapping and column_mapping['Client'] in row:
                            client_value = row[column_mapping['Client']]
                            if client_value and str(client_value).strip() != '':
                                # This looks like client assignments, skip for main numbers upload
                                continue
                        
                        # Case 3: Auto-detect range if no project provided
                        if not detected_range:
                            detected_range = detect_range_from_number(clean_number)
                            print(f"Auto-detected range: {detected_range} for number: {clean_number}")
                        
                        # Track range statistics
                        if detected_range not in range_stats:
                            range_stats[detected_range] = 0
                        range_stats[detected_range] += 1
                        
                        new_data.append({
                            'Project': detected_range,
                            'Number': clean_number,
                            'DateAdded': today_str
                        })
                        
                    except Exception as e:
                        print(f"Error processing row: {e}")
                        continue
                
                if not new_data:
                    return jsonify({'success': False, 'message': 'No valid numbers found in the file'})
                
                # Merge with existing unassigned data
                existing_data = read_unassigned_numbers()
                
                # Avoid duplicates (check both unassigned and assigned)
                existing_unassigned_set = {item['Number'] for item in existing_data}
                existing_assigned_set = {item['Number'] for item in read_assigned_numbers()}
                existing_set = existing_unassigned_set.union(existing_assigned_set)
                
                unique_new_data = [
                    item for item in new_data 
                    if item['Number'] not in existing_set
                ]
                
                # Count duplicates by range
                duplicate_stats = {}
                for item in new_data:
                    if item['Number'] in existing_set:
                        range_name = item['Project']
                        if range_name not in duplicate_stats:
                            duplicate_stats[range_name] = 0
                        duplicate_stats[range_name] += 1
                
                combined_data = existing_data + unique_new_data
                write_unassigned_numbers(combined_data)
                
                # Prepare detailed response
                range_details = []
                for range_name, count in range_stats.items():
                    duplicates = duplicate_stats.get(range_name, 0)
                    added = count - duplicates
                    range_details.append({
                        'range': range_name,
                        'total_processed': count,
                        'added': added,
                        'duplicates': duplicates
                    })
                
                return jsonify({
                    'success': True, 
                    'message': f'Successfully processed {len(new_data)} rows. Added {len(unique_new_data)} new numbers. {len(new_data) - len(unique_new_data)} duplicates skipped.',
                    'details': {
                        'total_processed': len(new_data),
                        'new_added': len(unique_new_data),
                        'duplicates_skipped': len(new_data) - len(unique_new_data),
                        'range_details': range_details
                    }
                })
                
            except Exception as e:
                import traceback
                error_details = traceback.format_exc()
                print(f"Error processing file: {error_details}")
                return jsonify({
                    'success': False, 
                    'message': f'Error processing file: {str(e)}. Please check the file format.'
                })
        
        return jsonify({'success': False, 'message': 'Please upload a CSV or text file'})
    
    return render_template('upload.html')

@upload_bp.route('/upload-client-assignments', methods=['POST'])
def upload_client_assignments():
    """Upload and process client assignments from CSV file"""
    if request.method == 'POST':
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file selected'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        if file and allowed_file(file.filename):
            try:
                file_extension = file.filename.lower().split('.')[-1]
                
                if file_extension in ['xlsx', 'xls']:
                    return jsonify({
                        'success': False, 
                        'message': 'Excel file processing not available without pandas. Please use CSV files.'
                    })
                elif file_extension == 'csv':
                    rows = read_csv_file(file)
                else:
                    # For text files in client assignments
                    rows = read_text_file(file)
                
                print(f"Client assignments file columns: {list(rows[0].keys()) if rows else []}")
                print(f"Total rows in file: {len(rows)}")
                
                if not rows:
                    return jsonify({'success': False, 'message': 'No data found in file'})
                
                # Auto-detect column names
                column_mapping = {}
                for col in rows[0].keys():
                    col_lower = str(col).lower().strip()
                    if 'client' in col_lower or 'name' in col_lower or 'customer' in col_lower:
                        column_mapping['Client'] = col
                    elif 'number' in col_lower or 'phone' in col_lower or 'num' in col_lower:
                        column_mapping['Number'] = col
                    elif 'project' in col_lower or 'range' in col_lower or 'type' in col_lower:
                        column_mapping['Project'] = col
                
                # Check required columns
                if 'Client' not in column_mapping:
                    return jsonify({
                        'success': False, 
                        'message': f'Could not find Client column. Available columns: {list(rows[0].keys()) if rows else []}'
                    })
                
                if 'Number' not in column_mapping:
                    return jsonify({
                        'success': False, 
                        'message': f'Could not find Number column. Available columns: {list(rows[0].keys()) if rows else []}'
                    })
                
                # Process client assignments
                clients_created = set()
                numbers_assigned = 0
                
                # Track skipped rows with reasons
                skipped_rows = {
                    'empty_client': 0,
                    'empty_number': 0,
                    'invalid_number': 0,
                    'already_assigned': 0,
                    'other_errors': 0,
                    'details': []  # Store details of skipped rows
                }
                
                today_str = datetime.now().strftime('%Y-%m-%d')
                
                # Read existing data
                existing_assigned = read_assigned_numbers()
                existing_unassigned = read_unassigned_numbers()
                
                assigned_numbers_set = {item['Number'] for item in existing_assigned}
                unassigned_numbers_dict = {item['Number']: item for item in existing_unassigned}
                
                new_assignments = []
                
                for index, row in enumerate(rows):
                    try:
                        # Get client and number values
                        client_name = str(row[column_mapping['Client']]).strip()
                        number_value = row[column_mapping['Number']]
                        
                        # Skip if client is empty
                        if not client_name:
                            skipped_rows['empty_client'] += 1
                            skipped_rows['details'].append({
                                'row': index + 2,  # +2 because of header and 0-based index
                                'client': client_name,
                                'number': str(number_value),
                                'reason': 'Empty client name'
                            })
                            continue
                        
                        # Skip if number is empty
                        if not number_value or str(number_value).strip() == '':
                            skipped_rows['empty_number'] += 1
                            skipped_rows['details'].append({
                                'row': index + 2,
                                'client': client_name,
                                'number': str(number_value),
                                'reason': 'Empty or invalid number'
                            })
                            continue
                        
                        # Clean the phone number
                        clean_number = clean_phone_number(number_value)
                        if not clean_number:
                            skipped_rows['invalid_number'] += 1
                            skipped_rows['details'].append({
                                'row': index + 2,
                                'client': client_name,
                                'number': str(number_value),
                                'reason': f'Invalid number format: {number_value}'
                            })
                            continue
                        
                        # Check if number is already assigned to any client
                        if clean_number in assigned_numbers_set:
                            skipped_rows['already_assigned'] += 1
                            # Find which client already has this number
                            current_owner = next((item['Client'] for item in existing_assigned if item['Number'] == clean_number), 'Unknown')
                            skipped_rows['details'].append({
                                'row': index + 2,
                                'client': client_name,
                                'number': clean_number,
                                'reason': f'Number already assigned to client: {current_owner}'
                            })
                            continue
                        
                        # Get project/range information
                        project = None
                        if 'Project' in column_mapping and column_mapping['Project'] in row and row[column_mapping['Project']]:
                            project = str(row[column_mapping['Project']]).strip()
                        else:
                            # Try to get from unassigned numbers or detect from number
                            if clean_number in unassigned_numbers_dict:
                                project = unassigned_numbers_dict[clean_number]['Project']
                            else:
                                project = detect_range_from_number(clean_number)
                        
                        # Process local number
                        local_number = process_local_number(clean_number, project)
                        
                        # Create assignment record
                        assignment = {
                            'Client': client_name,
                            'Project': project,
                            'Number': clean_number,
                            'LocalNumber': local_number,
                            'DateAdded': today_str,
                            'Range': project
                        }
                        
                        new_assignments.append(assignment)
                        clients_created.add(client_name)
                        numbers_assigned += 1
                        
                        # Remove from unassigned if it exists there
                        if clean_number in unassigned_numbers_dict:
                            del unassigned_numbers_dict[clean_number]
                        
                    except Exception as e:
                        skipped_rows['other_errors'] += 1
                        skipped_rows['details'].append({
                            'row': index + 2,
                            'client': str(row[column_mapping['Client']]) if 'Client' in column_mapping else 'Unknown',
                            'number': str(row[column_mapping['Number']]) if 'Number' in column_mapping else 'Unknown',
                            'reason': f'Processing error: {str(e)}'
                        })
                        print(f"Error processing row {index}: {e}")
                        continue
                
                if not new_assignments:
                    # Create detailed error message with skip reasons
                    skip_summary = f"No valid client assignments found. Skipped {len(rows)} rows. Reasons: "
                    skip_summary += f"Empty client: {skipped_rows['empty_client']}, "
                    skip_summary += f"Empty number: {skipped_rows['empty_number']}, "
                    skip_summary += f"Invalid number: {skipped_rows['invalid_number']}, "
                    skip_summary += f"Already assigned: {skipped_rows['already_assigned']}, "
                    skip_summary += f"Other errors: {skipped_rows['other_errors']}"
                    
                    return jsonify({
                        'success': False, 
                        'message': skip_summary,
                        'skip_details': skipped_rows
                    })
                
                # Update the databases
                updated_assigned = existing_assigned + new_assignments
                updated_unassigned = list(unassigned_numbers_dict.values())
                
                write_assigned_numbers(updated_assigned)
                write_unassigned_numbers(updated_unassigned)
                
                # Prepare detailed response with skip information
                total_skipped = sum([
                    skipped_rows['empty_client'],
                    skipped_rows['empty_number'], 
                    skipped_rows['invalid_number'],
                    skipped_rows['already_assigned'],
                    skipped_rows['other_errors']
                ])
                
                response_data = {
                    'success': True,
                    'message': f'Successfully processed client assignments. Assigned {numbers_assigned} numbers to {len(clients_created)} clients. Skipped {total_skipped} rows.',
                    'clients_created': len(clients_created),
                    'numbers_assigned': numbers_assigned,
                    'skipped_rows': total_skipped,
                    'skip_breakdown': {
                        'empty_client': skipped_rows['empty_client'],
                        'empty_number': skipped_rows['empty_number'],
                        'invalid_number': skipped_rows['invalid_number'],
                        'already_assigned': skipped_rows['already_assigned'],
                        'other_errors': skipped_rows['other_errors']
                    },
                    'details': {
                        'clients': list(clients_created),
                        'assignments_processed': len(new_assignments)
                    }
                }
                
                # Only include skip details if there were skipped rows (to avoid large responses)
                if total_skipped > 0 and total_skipped <= 50:  # Limit to 50 details to avoid huge responses
                    response_data['skip_details'] = skipped_rows['details'][:50]  # First 50 details
                elif total_skipped > 50:
                    response_data['skip_details'] = skipped_rows['details'][:50]
                    response_data['skip_message'] = f'Showing first 50 of {total_skipped} skipped rows. Download full report for complete details.'
                
                return jsonify(response_data)
                
            except Exception as e:
                import traceback
                error_details = traceback.format_exc()
                print(f"Error processing client assignments file: {error_details}")
                return jsonify({
                    'success': False, 
                    'message': f'Error processing file: {str(e)}. Please check the file format.'
                })
        
        return jsonify({'success': False, 'message': 'Please upload a CSV file'})
    
    return jsonify({'success': False, 'message': 'Invalid request method'})
# routes/assign.py
from flask import Blueprint, render_template, request, jsonify
from utils.database import read_unassigned_numbers, read_assigned_numbers, write_unassigned_numbers, write_assigned_numbers, process_local_number, get_range_summary
from datetime import datetime
import os
from flask import current_app

assign_bp = Blueprint('assign', __name__)

@assign_bp.route('/assign', methods=['GET', 'POST'])
def assign_numbers():
    if request.method == 'POST':
        client = request.form.get('client', '').strip()
        range_name = request.form.get('range', '').strip()
        count = request.form.get('count', '').strip()
        
        if not client or not range_name or not count:
            return jsonify({'success': False, 'message': 'Please fill all fields'})
        
        try:
            count = int(count)
            if count <= 0:
                return jsonify({'success': False, 'message': 'Count must be positive'})
        except ValueError:
            return jsonify({'success': False, 'message': 'Invalid count value'})
        
        unassigned_numbers = read_unassigned_numbers()
        assigned_numbers = read_assigned_numbers()  # Read assigned numbers to check for duplicates
        assigned_number_set = {item['Number'] for item in assigned_numbers}
        
        # Find matching available numbers
        matches = []
        for item in unassigned_numbers:
            if item['Project'].lower() == range_name.lower():
                # Check if number is already assigned
                if item['Number'] in assigned_number_set:
                    continue
                matches.append(item)
        
        if not matches:
            return jsonify({
                'success': False, 
                'message': f'No available numbers found for range "{range_name}"'
            })
        
        # Check if we have enough numbers
        available_count = len(matches)
        actual_count = min(count, available_count)
        
        # If not enough numbers, we'll assign what's available
        partial_assignment = actual_count < count
        
        today_str = datetime.now().strftime('%Y-%m-%d')
        assigned_numbers_list = []
        
        # Process only the available numbers (up to requested count)
        for i in range(actual_count):
            match = matches[i]
            raw_num = match['Number']
            local_num = process_local_number(raw_num, match['Project'])
            assigned_numbers_list.append({
                'Client': client,
                'Project': match['Project'],
                'Number': raw_num,
                'LocalNumber': local_num,
                'DateAdded': today_str,
                'Range': match['Project']
            })
        
        # Remove from unassigned and add to assigned
        updated_unassigned = [item for item in unassigned_numbers if item not in matches[:actual_count]]
        
        existing_assigned = assigned_numbers
        updated_assigned = existing_assigned + assigned_numbers_list
        
        write_unassigned_numbers(updated_unassigned)
        write_assigned_numbers(updated_assigned)
        
        local_numbers_only = [item['LocalNumber'] for item in assigned_numbers_list]
        export_filename = f"{client}_{range_name}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(local_numbers_only))
        
        response_data = {
            'success': True,
            'message': f'Assigned {actual_count} numbers to {client}',
            'assigned_count': actual_count,
            'local_numbers': local_numbers_only,
            'export_file': export_filename,
            'client': client,
            'range': range_name
        }
        
        # Add partial assignment info if applicable
        if partial_assignment:
            response_data['partial_assignment'] = True
            response_data['requested_count'] = count
            response_data['available_count'] = available_count
            response_data['message'] = f'Assigned {actual_count} numbers to {client} (only {available_count} available out of requested {count})'
        else:
            response_data['partial_assignment'] = False
        
        return jsonify(response_data)
    
    unassigned_numbers = read_unassigned_numbers()
    ranges = list(set([item['Project'] for item in unassigned_numbers]))
    
    # Get range summary for available counts
    range_summary = get_range_summary()
    
    return render_template('assign.html', ranges=ranges, range_summary=range_summary)

@assign_bp.route('/manual-entry', methods=['POST'])
def manual_entry():
    project = request.form.get('project', '').strip()
    numbers_text = request.form.get('numbers', '').strip()
    
    if not project or not numbers_text:
        return jsonify({'success': False, 'message': 'Please provide both project and numbers'})
    
    numbers = [num.strip() for num in numbers_text.replace(',', '\n').split('\n') if num.strip()]
    
    if not numbers:
        return jsonify({'success': False, 'message': 'No valid numbers found'})
    
    from utils.database import read_unassigned_numbers, write_unassigned_numbers, clean_phone_number, detect_range_from_number, read_assigned_numbers
    
    existing_numbers = read_unassigned_numbers()
    assigned_numbers = read_assigned_numbers()
    
    added_count = 0
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    for number in numbers:
        clean_number = clean_phone_number(number)
        if not clean_number:
            continue
            
        # Check if number already exists in unassigned or assigned
        unassigned_exists = any(item['Number'] == clean_number for item in existing_numbers)
        assigned_exists = any(item['Number'] == clean_number for item in assigned_numbers)
        
        if not unassigned_exists and not assigned_exists:
            final_project = project
            if project.lower() in ['auto', 'detect', '']:
                final_project = detect_range_from_number(clean_number)
            
            existing_numbers.append({
                'Project': final_project,
                'Number': clean_number,
                'DateAdded': today_str
            })
            added_count += 1
    
    write_unassigned_numbers(existing_numbers)
    
    return jsonify({
        'success': True,
        'message': f'Added {added_count} numbers to database',
        'added_count': added_count
    })

@assign_bp.route('/api/range-availability')
def range_availability():
    """API endpoint to get available counts for each range"""
    range_summary = get_range_summary()
    
    # Format the data for the frontend
    availability_data = {}
    for range_name, info in range_summary.items():
        availability_data[range_name] = {
            'available': info['available'],
            'total': info['total'],
            'assigned': info['assigned']
        }
    
    return jsonify(availability_data)

@assign_bp.route('/reassign-numbers', methods=['POST'])
def reassign_numbers():
    """Reassign numbers from one client to another"""
    data = request.get_json()
    source_client = data.get('source_client', '').strip()
    target_client = data.get('target_client', '').strip()
    numbers_to_reassign = data.get('numbers', [])
    
    if not source_client or not target_client or not numbers_to_reassign:
        return jsonify({'success': False, 'message': 'Source client, target client, and numbers are required'})
    
    if source_client == target_client:
        return jsonify({'success': False, 'message': 'Source and target clients must be different'})
    
    assigned_numbers = read_assigned_numbers()
    reassigned_count = 0
    reassigned_numbers = []
    
    for number_data in numbers_to_reassign:
        number = number_data.get('number', '').strip()
        range_name = number_data.get('range', '').strip()
        
        # Find and update the number
        for item in assigned_numbers:
            if (item['Client'] == source_client and 
                item['Number'] == number and 
                item['Project'] == range_name):
                
                item['Client'] = target_client
                item['DateAdded'] = datetime.now().strftime('%Y-%m-%d')
                reassigned_count += 1
                reassigned_numbers.append({
                    'number': number,
                    'local_number': item['LocalNumber'],
                    'range': range_name
                })
                break
    
    if reassigned_count > 0:
        write_assigned_numbers(assigned_numbers)
        
        # Create export file
        export_filename = f"reassign_{source_client}_to_{target_client}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        local_numbers = [item['local_number'] for item in reassigned_numbers]
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(local_numbers))
        
        return jsonify({
            'success': True,
            'message': f'Reassigned {reassigned_count} numbers from {source_client} to {target_client}',
            'reassigned_count': reassigned_count,
            'reassigned_numbers': reassigned_numbers,
            'local_numbers': local_numbers,
            'export_file': export_filename,
            'source_client': source_client,
            'target_client': target_client
        })
    else:
        return jsonify({
            'success': False, 
            'message': 'No matching numbers found to reassign'
        })

@assign_bp.route('/multi-range-assign', methods=['POST'])
def multi_range_assign():
    """Assign numbers from multiple ranges to a client - assign requested count from EACH range"""
    try:
        client = request.form.get('client', '').strip()
        ranges_text = request.form.get('ranges', '').strip()
        count = request.form.get('count', '').strip()
        
        if not client or not ranges_text or not count:
            return jsonify({'success': False, 'message': 'Client, ranges, and count are required'}), 400
        
        try:
            count_per_range = int(count)  # This is now count PER RANGE
            if count_per_range <= 0:
                return jsonify({'success': False, 'message': 'Count must be positive'}), 400
        except ValueError:
            return jsonify({'success': False, 'message': 'Invalid count value'}), 400
        
        # Parse ranges (comma or newline separated)
        selected_ranges = [r.strip() for r in ranges_text.replace(',', '\n').split('\n') if r.strip()]
        
        if not selected_ranges:
            return jsonify({'success': False, 'message': 'No valid ranges selected'}), 400
        
        unassigned_numbers = read_unassigned_numbers()
        assigned_numbers = read_assigned_numbers()
        
        # Create a set of all currently assigned numbers for duplicate checking
        assigned_number_set = {item['Number'] for item in assigned_numbers}
        
        # Create a set to track numbers we're going to assign in THIS operation
        numbers_to_assign_set = set()
        
        # First pass: collect available numbers by range
        available_by_range = {}
        for item in unassigned_numbers:
            range_name = item['Project']
            if range_name in selected_ranges:
                number = item['Number']
                
                # Check if number is already assigned
                if number in assigned_number_set:
                    continue  # Skip this number
                
                if range_name not in available_by_range:
                    available_by_range[range_name] = []
                available_by_range[range_name].append(item)
        
        # Second pass: select numbers, ensuring no duplicates within this operation
        range_summary = {}
        assigned_numbers_list = []
        today_str = datetime.now().strftime('%Y-%m-%d')
        total_assigned = 0
        ranges_with_insufficient = []
        ranges_with_numbers = []
        
        for range_name in selected_ranges:
            available_in_range = available_by_range.get(range_name, [])
            available_count = len(available_in_range)
            
            # Calculate how many to take from this range
            to_take = min(count_per_range, available_count)
            
            if to_take > 0:
                ranges_with_numbers.append(range_name)
                range_summary[range_name] = to_take
                
                # Take the numbers and add them to tracking set
                taken_from_range = 0
                for item in available_in_range:
                    if taken_from_range >= to_take:
                        break
                        
                    number = item['Number']
                    
                    # Check if this number is already being assigned in this operation
                    if number in numbers_to_assign_set:
                        continue
                    
                    # Add to tracking set to prevent duplicates
                    numbers_to_assign_set.add(number)
                    
                    raw_num = item['Number']
                    local_num = process_local_number(raw_num, item['Project'])
                    assigned_numbers_list.append({
                        'Client': client,
                        'Project': item['Project'],
                        'Number': raw_num,
                        'LocalNumber': local_num,
                        'DateAdded': today_str,
                        'Range': item['Project']
                    })
                    taken_from_range += 1
                    total_assigned += 1
                
                range_summary[range_name] = taken_from_range
            
            if to_take < count_per_range:
                ranges_with_insufficient.append({
                    'range': range_name,
                    'requested': count_per_range,
                    'available': available_count,
                    'assigned': range_summary.get(range_name, 0)
                })
        
        if total_assigned == 0:
            return jsonify({
                'success': False, 
                'message': f'No available numbers found in any of the selected ranges: {", ".join(selected_ranges)}'
            }), 400
        
        # Remove from unassigned and add to assigned
        # Filter out numbers that were just assigned
        numbers_to_assign_list = list(numbers_to_assign_set)
        updated_unassigned = []
        for item in unassigned_numbers:
            if item['Number'] not in numbers_to_assign_list:
                updated_unassigned.append(item)
        
        existing_assigned = assigned_numbers
        updated_assigned = existing_assigned + assigned_numbers_list
        
        # Write to files
        write_unassigned_numbers(updated_unassigned)
        write_assigned_numbers(updated_assigned)
        
        # Create export file
        local_numbers_only = [item['LocalNumber'] for item in assigned_numbers_list]
        export_filename = f"{client}_multi_range_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(local_numbers_only))
        
        # Prepare response message
        if len(ranges_with_insufficient) == 0:
            message = f'Assigned {count_per_range} numbers from EACH of {len(selected_ranges)} ranges to {client} (Total: {total_assigned} numbers)'
        else:
            insufficient_info = []
            for info in ranges_with_insufficient:
                if info['assigned'] == 0:
                    insufficient_info.append(f"{info['range']} (0 out of {info['requested']} - none available)")
                else:
                    insufficient_info.append(f"{info['range']} ({info['assigned']} out of {info['requested']})")
            
            if len(ranges_with_numbers) > 0:
                message = f'Assigned {count_per_range} numbers from {len(ranges_with_numbers)} ranges, partial from {len(ranges_with_insufficient)} ranges to {client} (Total: {total_assigned} numbers)'
            else:
                message = f'Partial assignment: {", ".join(insufficient_info)}. Total: {total_assigned} numbers assigned to {client}'
        
        response_data = {
            'success': True,
            'message': message,
            'assigned_count': total_assigned,
            'requested_per_range': count_per_range,
            'range_count': len(ranges_with_numbers),
            'range_summary': range_summary,
            'local_numbers': local_numbers_only,
            'export_file': export_filename,
            'client': client,
            'ranges': selected_ranges,
            'ranges_with_numbers': ranges_with_numbers,
            'insufficient_ranges': ranges_with_insufficient
        }
        
        if len(ranges_with_insufficient) > 0:
            response_data['partial_assignment'] = True
            response_data['insufficient_ranges'] = ranges_with_insufficient
        else:
            response_data['partial_assignment'] = False
        
        return jsonify(response_data)
        
    except Exception as e:
        # Log the error for debugging
        current_app.logger.error(f"Error in multi_range_assign: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'Internal server error: {str(e)}'
        }), 500


    """Assign numbers from multiple ranges to a client - assign requested count from EACH range"""
    client = request.form.get('client', '').strip()
    ranges_text = request.form.get('ranges', '').strip()
    count = request.form.get('count', '').strip()
    
    if not client or not ranges_text or not count:
        return jsonify({'success': False, 'message': 'Client, ranges, and count are required'})
    
    try:
        count_per_range = int(count)  # This is now count PER RANGE
        if count_per_range <= 0:
            return jsonify({'success': False, 'message': 'Count must be positive'})
    except ValueError:
        return jsonify({'success': False, 'message': 'Invalid count value'})
    
    # Parse ranges (comma or newline separated)
    selected_ranges = [r.strip() for r in ranges_text.replace(',', '\n').split('\n') if r.strip()]
    
    if not selected_ranges:
        return jsonify({'success': False, 'message': 'No valid ranges selected'})
    
    unassigned_numbers = read_unassigned_numbers()
    assigned_numbers = read_assigned_numbers()
    
    # Create a set of all currently assigned numbers for duplicate checking
    assigned_number_set = {item['Number'] for item in assigned_numbers}
    
    # Create a set to track numbers we're going to assign in THIS operation
    numbers_to_assign_set = set()
    
    # Group available numbers by range (excluding already assigned numbers)
    available_by_range = {}
    for item in unassigned_numbers:
        range_name = item['Project']
        if range_name in selected_ranges:
            number = item['Number']
            
            # Check if number is already assigned OR will be assigned in this operation
            if number in assigned_number_set or number in numbers_to_assign_set:
                continue  # Skip this number
            
            if range_name not in available_by_range:
                available_by_range[range_name] = []
            available_by_range[range_name].append(item)
    
    # Check availability for each range
    range_summary = {}
    assigned_numbers_list = []
    today_str = datetime.now().strftime('%Y-%m-%d')
    total_assigned = 0
    ranges_with_insufficient = []
    ranges_with_numbers = []
    
    for range_name in selected_ranges:
        available_in_range = available_by_range.get(range_name, [])
        available_count = len(available_in_range)
        
        # Calculate how many to take from this range
        to_take = min(count_per_range, available_count)
        
        if to_take > 0:
            ranges_with_numbers.append(range_name)
            range_summary[range_name] = to_take
            total_assigned += to_take
            
            # Take the numbers and add them to tracking set
            for i in range(to_take):
                item = available_in_range[i]
                number = item['Number']
                
                # Add to tracking set to prevent duplicates in this operation
                numbers_to_assign_set.add(number)
                
                raw_num = item['Number']
                local_num = process_local_number(raw_num, item['Project'])
                assigned_numbers_list.append({
                    'Client': client,
                    'Project': item['Project'],
                    'Number': raw_num,
                    'LocalNumber': local_num,
                    'DateAdded': today_str,
                    'Range': item['Project']
                })
        
        if to_take < count_per_range:
            ranges_with_insufficient.append({
                'range': range_name,
                'requested': count_per_range,
                'available': available_count,
                'assigned': to_take
            })
    
    if total_assigned == 0:
        return jsonify({
            'success': False, 
            'message': f'No available numbers found in any of the selected ranges: {", ".join(selected_ranges)}'
        })
    
    # Remove from unassigned and add to assigned
    # Filter out numbers that were just assigned
    updated_unassigned = []
    for item in unassigned_numbers:
        if item['Number'] not in numbers_to_assign_set:
            updated_unassigned.append(item)
    
    existing_assigned = assigned_numbers
    updated_assigned = existing_assigned + assigned_numbers_list
    
    write_unassigned_numbers(updated_unassigned)
    write_assigned_numbers(updated_assigned)
    
    local_numbers_only = [item['LocalNumber'] for item in assigned_numbers_list]
    export_filename = f"{client}_multi_range_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
    export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
    
    with open(export_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(local_numbers_only))
    
    # Prepare response message
    if len(ranges_with_insufficient) == 0:
        message = f'Assigned {count_per_range} numbers from EACH of {len(selected_ranges)} ranges to {client} (Total: {total_assigned} numbers)'
    else:
        insufficient_info = []
        for info in ranges_with_insufficient:
            if info['assigned'] == 0:
                insufficient_info.append(f"{info['range']} (0 out of {info['requested']} - none available)")
            else:
                insufficient_info.append(f"{info['range']} ({info['assigned']} out of {info['requested']})")
        
        if len(ranges_with_numbers) > 0:
            message = f'Assigned {count_per_range} numbers from {len(ranges_with_numbers)} ranges, partial from {len(ranges_with_insufficient)} ranges to {client} (Total: {total_assigned} numbers)'
        else:
            message = f'Partial assignment: {", ".join(insufficient_info)}. Total: {total_assigned} numbers assigned to {client}'
    
    response_data = {
        'success': True,
        'message': message,
        'assigned_count': total_assigned,
        'requested_per_range': count_per_range,
        'range_count': len(ranges_with_numbers),
        'range_summary': range_summary,
        'local_numbers': local_numbers_only,
        'export_file': export_filename,
        'client': client,
        'ranges': selected_ranges,
        'ranges_with_numbers': ranges_with_numbers,
        'insufficient_ranges': ranges_with_insufficient
    }
    
    if len(ranges_with_insufficient) > 0:
        response_data['partial_assignment'] = True
        response_data['insufficient_ranges'] = ranges_with_insufficient
    else:
        response_data['partial_assignment'] = False
    
    return jsonify(response_data)
@assign_bp.route('/api/client-numbers/<client_name>')
def get_client_numbers(client_name):
    """Get all numbers assigned to a specific client"""
    assigned_numbers = read_assigned_numbers()
    client_numbers = [item for item in assigned_numbers if item['Client'] == client_name]
    
    # Group by range
    numbers_by_range = {}
    for item in client_numbers:
        range_name = item['Project']
        if range_name not in numbers_by_range:
            numbers_by_range[range_name] = []
        numbers_by_range[range_name].append({
            'number': item['Number'],
            'local_number': item['LocalNumber'],
            'date_added': item['DateAdded']
        })
    
    # Calculate total assigned count per range
    range_summary = {}
    for range_name, numbers in numbers_by_range.items():
        range_summary[range_name] = len(numbers)
    
    return jsonify({
        'client': client_name,
        'total_numbers': len(client_numbers),
        'numbers_by_range': numbers_by_range,
        'range_summary': range_summary
    })

@assign_bp.route('/unassign-numbers', methods=['POST'])
def unassign_numbers():
    """Unassign numbers from a client and return them to available pool"""
    client = request.form.get('client', '').strip()
    ranges_text = request.form.get('ranges', '').strip()
    count = request.form.get('count', '').strip()
    
    if not client:
        return jsonify({'success': False, 'message': 'Client name is required'})
    
    try:
        count = int(count) if count else 0
        if count < 0:
            return jsonify({'success': False, 'message': 'Count must be positive'})
    except ValueError:
        return jsonify({'success': False, 'message': 'Invalid count value'})
    
    # Parse ranges (comma or newline separated)
    selected_ranges = []
    if ranges_text:
        selected_ranges = [r.strip() for r in ranges_text.replace(',', '\n').split('\n') if r.strip()]
    
    assigned_numbers = read_assigned_numbers()
    unassigned_numbers = read_unassigned_numbers()
    
    # Filter numbers for the specified client and ranges
    numbers_to_unassign = []
    numbers_to_keep = []
    
    for item in assigned_numbers:
        if item['Client'] == client:
            # If ranges specified, check if number is in selected ranges
            if selected_ranges and item['Project'] not in selected_ranges:
                numbers_to_keep.append(item)
            else:
                numbers_to_unassign.append(item)
        else:
            numbers_to_keep.append(item)
    
    if not numbers_to_unassign:
        return jsonify({
            'success': False, 
            'message': f'No numbers found for client "{client}"' + 
                       (f' in ranges: {", ".join(selected_ranges)}' if selected_ranges else '')
        })
    
    # If count specified, limit to that count
    if count > 0:
        numbers_to_unassign = numbers_to_unassign[:count]
    
    # Prepare response data
    unassigned_count = len(numbers_to_unassign)
    unassigned_numbers_list = []
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    # Add numbers back to unassigned pool
    for item in numbers_to_unassign:
        # Create new entry for unassigned numbers
        unassigned_entry = {
            'Project': item['Project'],
            'Number': item['Number'],
            'DateAdded': today_str
        }
        unassigned_numbers.append(unassigned_entry)
        
        # Store for response
        unassigned_numbers_list.append({
            'number': item['Number'],
            'local_number': item['LocalNumber'],
            'range': item['Project'],
            'date_assigned': item['DateAdded']
        })
    
    # Update databases
    write_assigned_numbers(numbers_to_keep)
    write_unassigned_numbers(unassigned_numbers)
    
    # Create export file
    local_numbers = [item['local_number'] for item in unassigned_numbers_list]
    export_filename = f"unassigned_{client}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
    export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
    
    with open(export_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(local_numbers))
    
    # Group by range for summary
    range_summary = {}
    for item in unassigned_numbers_list:
        range_name = item['range']
        if range_name not in range_summary:
            range_summary[range_name] = 0
        range_summary[range_name] += 1
    
    message = f'Unassigned {unassigned_count} numbers from {client}'
    if selected_ranges:
        message += f' from ranges: {", ".join(selected_ranges)}'
    
    return jsonify({
        'success': True,
        'message': message,
        'unassigned_count': unassigned_count,
        'range_count': len(range_summary),
        'range_summary': range_summary,
        'local_numbers': local_numbers,
        'export_file': export_filename,
        'client': client,
        'ranges': selected_ranges if selected_ranges else 'All ranges'
    })
@assign_bp.route('/cleanup-duplicates', methods=['POST'])
def cleanup_duplicates():
    """Clean up duplicate number assignments"""
    try:
        from utils.database import cleanup_duplicate_assignments, get_duplicate_report
        
        # Get current duplicates
        before_report = get_duplicate_report()
        
        # Clean up duplicates
        result = cleanup_duplicate_assignments()
        
        # Get after report
        after_report = get_duplicate_report()
        
        return jsonify({
            'success': True,
            'message': f'Removed {result["duplicates_removed"]} duplicate assignments',
            'details': {
                'before': result['total_before'],
                'after': result['total_after'],
                'duplicates_removed': result['duplicates_removed'],
                'moved_to_unassigned': len(result['moved_to_unassigned']),
                'before_duplicates': before_report['total_duplicate_assignments'],
                'after_duplicates': after_report['total_duplicate_assignments']
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error cleaning duplicates: {str(e)}'
        })

@assign_bp.route('/api/duplicate-report')
def duplicate_report():
    """Get report of duplicate assignments"""
    from utils.database import get_duplicate_report
    
    report = get_duplicate_report()
    
    return jsonify(report)

@assign_bp.route('/fix-client-duplicates', methods=['POST'])
def fix_client_duplicates_route():
    """Fix duplicates between two specific clients"""
    data = request.get_json()
    client1 = data.get('client1', '').strip()
    client2 = data.get('client2', '').strip()
    
    if not client1 or not client2:
        return jsonify({'success': False, 'message': 'Both client names are required'})
    
    from utils.database import fix_client_duplicates
    
    result = fix_client_duplicates(client1, client2)
    
    return jsonify(result)
@assign_bp.route('/bulk-unassign', methods=['POST'])
def bulk_unassign():
    """Bulk unassign specific numbers from a client"""
    data = request.get_json()
    client = data.get('client', '').strip()
    numbers_to_unassign = data.get('numbers', [])
    
    if not client or not numbers_to_unassign:
        return jsonify({'success': False, 'message': 'Client and numbers are required'})
    
    assigned_numbers = read_assigned_numbers()
    unassigned_numbers = read_unassigned_numbers()
    
    unassigned_count = 0
    unassigned_list = []
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    for number_data in numbers_to_unassign:
        number = number_data.get('number', '').strip()
        range_name = number_data.get('range', '').strip()
        
        # Find and remove from assigned
        for i, item in enumerate(assigned_numbers):
            if (item['Client'] == client and 
                item['Number'] == number and 
                item['Project'] == range_name):
                
                # Add to unassigned
                unassigned_numbers.append({
                    'Project': item['Project'],
                    'Number': item['Number'],
                    'DateAdded': today_str
                })
                
                # Store for response
                unassigned_list.append({
                    'number': item['Number'],
                    'local_number': item['LocalNumber'],
                    'range': item['Project']
                })
                
                # Remove from assigned
                assigned_numbers.pop(i)
                unassigned_count += 1
                break
    
    if unassigned_count == 0:
        return jsonify({'success': False, 'message': 'No matching numbers found to unassign'})
    
    # Update databases
    write_assigned_numbers(assigned_numbers)
    write_unassigned_numbers(unassigned_numbers)
    
    # Create export file
    local_numbers = [item['local_number'] for item in unassigned_list]
    export_filename = f"bulk_unassign_{client}_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.txt"
    export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
    
    with open(export_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(local_numbers))
    
    # Group by range
    range_summary = {}
    for item in unassigned_list:
        range_name = item['range']
        if range_name not in range_summary:
            range_summary[range_name] = 0
        range_summary[range_name] += 1
    
    return jsonify({
        'success': True,
        'message': f'Unassigned {unassigned_count} numbers from {client}',
        'unassigned_count': unassigned_count,
        'range_count': len(range_summary),
        'range_summary': range_summary,
        'local_numbers': local_numbers,
        'export_file': export_filename,
        'client': client
    })
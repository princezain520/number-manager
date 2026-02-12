# routes/duplicate_management.py
from flask import Blueprint, Response, request, send_file, render_template
import os
import csv
from datetime import datetime
from io import StringIO
from collections import Counter
from utils.database import (
    read_assigned_numbers, read_unassigned_numbers, 
    write_assigned_numbers, write_unassigned_numbers
)

# Define the blueprint
duplicate_bp = Blueprint('duplicate_bp', __name__)

def find_duplicate_numbers():
    """Find ALL duplicate numbers - SAME LOGIC AS DASHBOARD"""
    try:
        assigned = read_assigned_numbers() or []
        unassigned = read_unassigned_numbers() or []
        
        # Extract all numbers
        assigned_numbers = []
        unassigned_numbers = []
        
        # Track client information
        number_to_clients = {}
        
        # Process assigned numbers
        for item in assigned:
            number = str(item.get('Number', '')).strip()
            client = str(item.get('Client', 'Unknown')).strip()
            
            if number:
                assigned_numbers.append(number)
                if number not in number_to_clients:
                    number_to_clients[number] = set()
                number_to_clients[number].add(client)
        
        # Process unassigned numbers
        for item in unassigned:
            number = str(item.get('Number', '')).strip()
            if number:
                unassigned_numbers.append(number)
        
        # Count occurrences
        assigned_counter = Counter(assigned_numbers)
        unassigned_counter = Counter(unassigned_numbers)
        
        # Find all numbers that appear more than once anywhere
        all_numbers = set(assigned_numbers + unassigned_numbers)
        duplicate_numbers = {}
        
        for number in all_numbers:
            assigned_count = assigned_counter.get(number, 0)
            unassigned_count = unassigned_counter.get(number, 0)
            total_count = assigned_count + unassigned_count
            
            if total_count > 1:  # This number is a duplicate
                duplicate_info = {
                    'assigned_count': assigned_count,
                    'unassigned_count': unassigned_count,
                    'total_count': total_count,
                    'type': 'unknown',
                    'clients': []
                }
                
                # Determine duplicate type
                if assigned_count > 1:
                    duplicate_info['type'] = 'multiple_clients'
                    if number in number_to_clients:
                        duplicate_info['clients'] = list(number_to_clients[number])
                elif unassigned_count > 1:
                    duplicate_info['type'] = 'unassigned_duplicate'
                elif assigned_count > 0 and unassigned_count > 0:
                    duplicate_info['type'] = 'cross_assignment'
                    if number in number_to_clients:
                        duplicate_info['clients'] = list(number_to_clients[number])
                elif assigned_count > 1 and unassigned_count > 0:
                    duplicate_info['type'] = 'mixed_duplicate'
                    if number in number_to_clients:
                        duplicate_info['clients'] = list(number_to_clients[number])
                
                duplicate_numbers[number] = duplicate_info
        
        return duplicate_numbers
        
    except Exception as e:
        print(f"Error in find_duplicate_numbers: {e}")
        return {}

def get_duplicate_statistics():
    """Get comprehensive duplicate statistics"""
    duplicate_numbers = find_duplicate_numbers()
    
    if not duplicate_numbers:
        return {
            'total_duplicate_numbers': 0,
            'total_duplicate_occurrences': 0,
            'assigned_duplicates': 0,
            'unassigned_duplicates': 0,
            'cross_duplicates': 0,
            'mixed_duplicates': 0,
            'has_duplicates': False
        }
    
    # Calculate statistics
    total_duplicate_numbers = len(duplicate_numbers)
    total_duplicate_occurrences = sum([info['total_count'] - 1 for info in duplicate_numbers.values()])
    
    # Count by type
    assigned_duplicates = sum(1 for info in duplicate_numbers.values() if info['type'] == 'multiple_clients')
    unassigned_duplicates = sum(1 for info in duplicate_numbers.values() if info['type'] == 'unassigned_duplicate')
    cross_duplicates = sum(1 for info in duplicate_numbers.values() if info['type'] == 'cross_assignment')
    mixed_duplicates = sum(1 for info in duplicate_numbers.values() if info['type'] == 'mixed_duplicate')
    
    # Calculate total clients affected
    total_clients_affected = 0
    for info in duplicate_numbers.values():
        total_clients_affected += len(info.get('clients', []))
    
    return {
        'total_duplicate_numbers': total_duplicate_numbers,
        'total_duplicate_occurrences': total_duplicate_occurrences,
        'assigned_duplicates': assigned_duplicates,
        'unassigned_duplicates': unassigned_duplicates,
        'cross_duplicates': cross_duplicates,
        'mixed_duplicates': mixed_duplicates,
        'total_clients_affected': total_clients_affected,
        'has_duplicates': total_duplicate_numbers > 0
    }

@duplicate_bp.route('/duplicate-management')
def duplicate_management():
    """Render the duplicate management page"""
    return render_template('duplicate_management.html')

@duplicate_bp.route('/api/scan-duplicates')
def api_scan_duplicates():
    """API endpoint to scan for duplicates - returns CSV"""
    try:
        duplicate_numbers = find_duplicate_numbers()
        stats = get_duplicate_statistics()
        
        # Create CSV in memory
        si = StringIO()
        writer = csv.writer(si)
        
        # Write header and summary
        writer.writerow(['DUPLICATE NUMBERS SCAN REPORT'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow([''])
        writer.writerow(['SUMMARY'])
        writer.writerow(['Total Duplicate Numbers', str(stats['total_duplicate_numbers'])])
        writer.writerow(['Total Duplicate Occurrences', str(stats['total_duplicate_occurrences'])])
        writer.writerow(['Status', 'FOUND' if stats['has_duplicates'] else 'CLEAN'])
        
        # Type breakdown
        writer.writerow([''])
        writer.writerow(['BREAKDOWN BY TYPE'])
        writer.writerow(['Type', 'Count'])
        writer.writerow(['Multiple Clients', str(stats['assigned_duplicates'])])
        writer.writerow(['Unassigned Duplicates', str(stats['unassigned_duplicates'])])
        writer.writerow(['Cross Assignments', str(stats['cross_duplicates'])])
        writer.writerow(['Mixed Duplicates', str(stats['mixed_duplicates'])])
        
        # Detailed list
        writer.writerow([''])
        writer.writerow(['DETAILED DUPLICATE LIST'])
        writer.writerow(['Phone Number', 'Type', 'Assigned Count', 'Unassigned Count', 'Total Count', 'Clients'])
        
        for number, info in sorted(duplicate_numbers.items()):
            writer.writerow([
                number,
                info['type'].replace('_', ' ').title(),
                str(info['assigned_count']),
                str(info['unassigned_count']),
                str(info['total_count']),
                ', '.join(info.get('clients', [])) if info.get('clients') else 'N/A'
            ])
        
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_scan_report.csv"}
        )
        
    except Exception as e:
        si = StringIO()
        writer = csv.writer(si)
        writer.writerow(['ERROR REPORT'])
        writer.writerow(['Timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Error', f'Error scanning duplicates: {str(e)}'])
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_scan_error.csv"}
        ), 500

@duplicate_bp.route('/api/fix-duplicates', methods=['POST'])
def api_fix_duplicates():
    """API endpoint to fix duplicates - returns CSV"""
    try:
        # Get current data
        assigned = read_assigned_numbers() or []
        unassigned = read_unassigned_numbers() or []
        
        # Find duplicates
        duplicate_numbers = find_duplicate_numbers()
        stats = get_duplicate_statistics()
        
        # Create CSV response
        si = StringIO()
        writer = csv.writer(si)
        
        writer.writerow(['DUPLICATE NUMBERS FIX REPORT'])
        writer.writerow(['Action Timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow([''])
        
        if not duplicate_numbers:
            writer.writerow(['STATUS', 'No duplicate numbers found to fix'])
            writer.writerow(['ACTION', 'No action required'])
            output = si.getvalue()
            return Response(
                output,
                mimetype="text/csv",
                headers={"Content-disposition": "attachment; filename=duplicate_fix_report.csv"}
            )
        
        writer.writerow(['BEFORE FIX - SUMMARY'])
        writer.writerow(['Total Duplicate Numbers', str(stats['total_duplicate_numbers'])])
        writer.writerow(['Total Duplicate Occurrences', str(stats['total_duplicate_occurrences'])])
        
        # Fix logic
        writer.writerow([''])
        writer.writerow(['FIXING PROCESS'])
        
        # Separate duplicate and non-duplicate items
        clean_assigned = []
        duplicate_items = []
        
        for item in assigned:
            number = str(item.get('Number', '')).strip()
            if number in duplicate_numbers:
                duplicate_items.append(item)
            else:
                clean_assigned.append(item)
        
        # Add each duplicate number to unassigned (only once per number)
        clean_unassigned = unassigned.copy()
        moved_numbers = []
        
        # Keep track of numbers already in unassigned
        existing_unassigned_numbers = {str(item.get('Number', '')).strip() for item in clean_unassigned}
        
        for number, info in duplicate_numbers.items():
            if number not in existing_unassigned_numbers:
                # Get project info from first occurrence
                first_item = next((item for item in duplicate_items if str(item.get('Number', '')).strip() == number), None)
                if first_item:
                    clean_unassigned.append({
                        'Project': first_item.get('Project', 'Default Project'),
                        'Number': number,
                        'DateAdded': datetime.now().strftime('%Y-%m-%d')
                    })
                    moved_numbers.append({
                        'number': number,
                        'project': first_item.get('Project', 'Default Project'),
                        'clients': info.get('clients', []),
                        'type': info['type']
                    })
                    existing_unassigned_numbers.add(number)
        
        # Write updated data
        write_assigned_numbers(clean_assigned)
        write_unassigned_numbers(clean_unassigned)
        
        # After fix summary
        writer.writerow([''])
        writer.writerow(['AFTER FIX - SUMMARY'])
        writer.writerow(['Duplicate Assignments Removed', str(len(duplicate_items))])
        writer.writerow(['Numbers Moved to Unassigned', str(len(moved_numbers))])
        writer.writerow(['Status', 'FIX APPLIED SUCCESSFULLY'])
        
        # Detailed moved numbers
        if moved_numbers:
            writer.writerow([''])
            writer.writerow(['MOVED NUMBERS DETAILS'])
            writer.writerow(['Phone Number', 'Type', 'Project', 'Removed From Clients'])
            
            for moved in moved_numbers:
                writer.writerow([
                    moved['number'],
                    moved['type'].replace('_', ' ').title(),
                    moved.get('project', 'Default Project'),
                    ', '.join(moved['clients']) if moved['clients'] else 'N/A'
                ])
        
        # Also save to file
        report_file = f"duplicate_fix_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        report_path = os.path.join('exports', report_file)
        os.makedirs('exports', exist_ok=True)
        
        with open(report_path, 'w', newline='', encoding='utf-8') as f:
            f.write(si.getvalue())
        
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": f"attachment; filename={report_file}"}
        )
        
    except Exception as e:
        si = StringIO()
        writer = csv.writer(si)
        writer.writerow(['ERROR REPORT'])
        writer.writerow(['Timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Error', f'Error fixing duplicates: {str(e)}'])
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_fix_error.csv"}
        ), 500

@duplicate_bp.route('/api/get-duplicate-stats')
def api_get_duplicate_stats():
    """API endpoint to get duplicate statistics - returns CSV"""
    try:
        stats = get_duplicate_statistics()
        
        si = StringIO()
        writer = csv.writer(si)
        
        writer.writerow(['DUPLICATE STATISTICS REPORT'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow([''])
        
        writer.writerow(['STATISTIC', 'VALUE'])
        writer.writerow(['Total Duplicate Numbers', str(stats['total_duplicate_numbers'])])
        writer.writerow(['Total Duplicate Occurrences', str(stats['total_duplicate_occurrences'])])
        writer.writerow(['System Status', 'HAS DUPLICATES' if stats['has_duplicates'] else 'CLEAN'])
        
        writer.writerow([''])
        writer.writerow(['BREAKDOWN'])
        writer.writerow(['Type', 'Count'])
        writer.writerow(['Multiple Clients', str(stats['assigned_duplicates'])])
        writer.writerow(['Unassigned Duplicates', str(stats['unassigned_duplicates'])])
        writer.writerow(['Cross Assignments', str(stats['cross_duplicates'])])
        writer.writerow(['Mixed Duplicates', str(stats['mixed_duplicates'])])
        
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_statistics.csv"}
        )
    except Exception as e:
        si = StringIO()
        writer = csv.writer(si)
        writer.writerow(['ERROR REPORT'])
        writer.writerow(['Timestamp', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Error', f'Error getting duplicate stats: {str(e)}'])
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_stats_error.csv"}
        ), 500

@duplicate_bp.route('/api/check-duplicates')
def api_check_duplicates():
    """Quick check for duplicates - returns simple CSV"""
    try:
        stats = get_duplicate_statistics()
        
        si = StringIO()
        writer = csv.writer(si)
        
        writer.writerow(['Status', 'Count', 'Message', 'Timestamp'])
        
        if stats['has_duplicates']:
            writer.writerow([
                'WARNING',
                str(stats['total_duplicate_numbers']),
                f"Found {stats['total_duplicate_numbers']} duplicate numbers",
                datetime.now().isoformat()
            ])
        else:
            writer.writerow([
                'OK',
                '0',
                'No duplicate numbers found',
                datetime.now().isoformat()
            ])
        
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_check.csv"}
        )
    except Exception as e:
        si = StringIO()
        writer = csv.writer(si)
        writer.writerow(['Status', 'Error', 'Timestamp'])
        writer.writerow(['ERROR', f'Error checking duplicates: {str(e)}', datetime.now().isoformat()])
        output = si.getvalue()
        return Response(
            output,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=duplicate_check_error.csv"}
        ), 500

@duplicate_bp.route('/download-report/<filename>')
def download_report(filename):
    """Download report file"""
    path = os.path.join('exports', filename)
    if os.path.exists(path):
        return send_file(path, as_attachment=True, download_name=filename)
    return "Report not found", 404
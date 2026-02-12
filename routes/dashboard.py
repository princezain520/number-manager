# routes/dashboard.py
from flask import Blueprint, render_template, jsonify, request, Response, send_file, current_app
from utils.database import read_unassigned_numbers, read_assigned_numbers, get_range_summary, get_clients_list, read_assigned_numbers_simple, get_clients_list_simple
import os
from datetime import datetime
import csv
from io import StringIO, BytesIO
from collections import Counter
import zipfile

dashboard_bp = Blueprint('dashboard', __name__)

def get_duplicate_stats():
    """Get duplicate statistics for the dashboard - CONSISTENT LOGIC"""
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
                duplicate_numbers[number] = {
                    'assigned_count': assigned_count,
                    'unassigned_count': unassigned_count,
                    'total_count': total_count
                }
        
        # Calculate statistics
        total_duplicate_numbers = len(duplicate_numbers)
        total_duplicate_occurrences = sum([info['total_count'] - 1 for info in duplicate_numbers.values()])
        
        return {
            'total_duplicate_numbers': total_duplicate_numbers,
            'duplicate_assignments': total_duplicate_occurrences,
            'has_duplicates': total_duplicate_numbers > 0
        }
    except Exception as e:
        print(f"Error getting duplicate stats: {e}")
        return {
            'total_duplicate_numbers': 0,
            'duplicate_assignments': 0,
            'has_duplicates': False
        }

def get_client_stats():
    """Get accurate client statistics (only clients with actual numbers)"""
    try:
        assigned = read_assigned_numbers() or []
        
        # Count numbers per client
        client_counter = Counter()
        for item in assigned:
            client = item.get('Client', '').strip()
            number = str(item.get('Number', '')).strip()
            if client and number:
                client_counter[client] += 1
        
        # Convert to list format, filtering out clients with 0 numbers
        clients = []
        for client, count in client_counter.most_common():
            if count > 0:  # Only include clients with numbers
                clients.append({
                    'name': client,
                    'count': count
                })
        
        return clients
    except Exception as e:
        print(f"Error getting client stats: {e}")
        return []

@dashboard_bp.route('/')
def index():
    try:
        unassigned_numbers = read_unassigned_numbers() or []
        assigned_numbers = read_assigned_numbers() or []
        range_summary = get_range_summary() or {}
        
        # Get accurate client list (only clients with numbers)
        clients = get_client_stats()
        
        # Calculate totals
        total_numbers = len(unassigned_numbers) + len(assigned_numbers)
        available_count = len(unassigned_numbers)
        assigned_count = len(assigned_numbers)
        
        # Get duplicate stats
        duplicate_stats = get_duplicate_stats()
        
        # Calculate client distribution (for dashboard stats)
        client_distribution = {}
        for client in clients:
            client_distribution[client['name']] = client['count']
        
        # Get recent activity (last 10 assignments)
        recent_activity = []
        try:
            # Take last 10 assigned numbers
            recent_assignments = assigned_numbers[-10:] if len(assigned_numbers) > 10 else assigned_numbers
            for num in recent_assignments:
                recent_activity.append({
                    'number': num.get('Number', ''),
                    'client': num.get('Client', 'Unknown'),
                    'date': num.get('DateAdded', ''),
                    'project': num.get('Project', 'Unknown')
                })
        except Exception as e:
            print(f"Error getting recent activity: {e}")
            recent_activity = []
        
        # Sort by date (newest first)
        recent_activity.sort(key=lambda x: x.get('date', ''), reverse=True)
        
        # Create dashboard stats
        dashboard_stats = {
            'total_numbers': total_numbers,
            'available_count': available_count,
            'assigned_count': assigned_count,
            'available_percentage': round((available_count / total_numbers * 100), 2) if total_numbers > 0 else 0,
            'assigned_percentage': round((assigned_count / total_numbers * 100), 2) if total_numbers > 0 else 0,
            'active_clients': len(clients),
            'duplicate_stats': duplicate_stats,
            'recent_activity_count': len(recent_activity),
            'recent_activity': recent_activity,
            'client_distribution': client_distribution,
            'has_duplicates': duplicate_stats.get('has_duplicates', False),
            'duplicate_warning': duplicate_stats.get('total_duplicate_numbers', 0) > 0
        }
        
        return render_template('index.html', 
                             main_count=total_numbers,
                             range_summary=range_summary,
                             clients=clients,
                             dashboard_stats=dashboard_stats)
                             
    except Exception as e:
        print(f"Error in dashboard: {e}")
        import traceback
        traceback.print_exc()
        
        # Return default values
        return render_template('index.html', 
                             main_count=0,
                             range_summary={},
                             clients=[],
                             dashboard_stats={
                                 'total_numbers': 0,
                                 'available_count': 0,
                                 'assigned_count': 0,
                                 'available_percentage': 0,
                                 'assigned_percentage': 0,
                                 'active_clients': 0,
                                 'duplicate_stats': get_duplicate_stats(),
                                 'recent_activity_count': 0,
                                 'recent_activity': [],
                                 'client_distribution': {},
                                 'has_duplicates': False,
                                 'duplicate_warning': False
                             })

@dashboard_bp.route('/export-client/<client_name>')
def export_client(client_name):
    """Export client numbers to CSV - OPTIMIZED FOR LARGE FILES"""
    try:
        # Use the simpler function for faster reading
        assigned = read_assigned_numbers_simple() or []
        
        # Filter numbers for this client
        client_numbers = []
        for item in assigned:
            client = item.get('Client', '').strip()
            if client == client_name:
                # Clean the data to avoid None values
                cleaned_item = {
                    'Number': item.get('Number', ''),
                    'Project': item.get('Project', ''),
                    'DateAdded': item.get('DateAdded', ''),
                    'LocalNumber': item.get('LocalNumber', '')
                }
                client_numbers.append(cleaned_item)
        
        if not client_numbers:
            return f"No numbers found for client: {client_name}", 404
        
        # For very large files, use streaming response
        if len(client_numbers) > 1000:
            return export_client_large(client_name, client_numbers)
        
        # Create CSV in memory for smaller files
        si = StringIO()
        writer = csv.writer(si)
        
        # Write header with metadata
        writer.writerow(['Client Export Report'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Client Name', client_name])
        writer.writerow(['Total Numbers', len(client_numbers)])
        writer.writerow([''])
        writer.writerow(['Phone Number', 'Local Number', 'Project', 'Date Assigned'])
        
        # Write data
        for item in client_numbers:
            writer.writerow([
                item.get('Number', ''),
                item.get('LocalNumber', ''),
                item.get('Project', ''),
                item.get('DateAdded', '')
            ])
        
        output = si.getvalue()
        
        # Create filename
        filename = f"{client_name}_numbers_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
        
        return Response(
            output,
            mimetype="text/csv",
            headers={
                "Content-disposition": f"attachment; filename={filename}",
                "Content-Type": "text/csv; charset=utf-8"
            }
        )
        
    except Exception as e:
        print(f"Error exporting client data: {e}")
        return f"Error exporting client data: {str(e)}", 500

def export_client_large(client_name, client_numbers):
    """Stream large CSV files to avoid memory issues"""
    def generate():
        # Create a BytesIO buffer
        output = BytesIO()
        
        # Write BOM for UTF-8 to ensure Excel compatibility
        yield b'\xef\xbb\xbf'
        
        # Create CSV writer with BytesIO
        writer = csv.writer(output)
        
        # Write metadata rows
        writer.writerow(['Client Export Report'])
        writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
        writer.writerow(['Client Name', client_name])
        writer.writerow(['Total Numbers', len(client_numbers)])
        writer.writerow([])
        writer.writerow(['Phone Number', 'Local Number', 'Project', 'Date Assigned'])
        
        yield output.getvalue()
        output.truncate(0)
        output.seek(0)
        
        # Write data in chunks
        chunk_size = 1000
        for i in range(0, len(client_numbers), chunk_size):
            chunk = client_numbers[i:i + chunk_size]
            
            for item in chunk:
                writer.writerow([
                    item.get('Number', ''),
                    item.get('LocalNumber', ''),
                    item.get('Project', ''),
                    item.get('DateAdded', '')
                ])
            
            yield output.getvalue()
            output.truncate(0)
            output.seek(0)
    
    filename = f"{client_name}_numbers_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    
    return Response(
        generate(),
        mimetype="text/csv",
        headers={
            "Content-disposition": f"attachment; filename={filename}",
            "Content-Type": "text/csv; charset=utf-8",
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )

@dashboard_bp.route('/export-client-zip/<client_name>')
def export_client_zip(client_name):
    """Export client numbers in ZIP format with multiple files for very large datasets"""
    try:
        assigned = read_assigned_numbers_simple() or []
        
        # Filter numbers for this client
        client_numbers = []
        for item in assigned:
            client = item.get('Client', '').strip()
            if client == client_name:
                cleaned_item = {
                    'Number': item.get('Number', ''),
                    'Project': item.get('Project', ''),
                    'DateAdded': item.get('DateAdded', ''),
                    'LocalNumber': item.get('LocalNumber', '')
                }
                client_numbers.append(cleaned_item)
        
        if not client_numbers:
            return f"No numbers found for client: {client_name}", 404
        
        # Create ZIP file in memory
        zip_buffer = BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            # If data is very large, split into multiple CSV files
            max_per_file = 50000  # 50K numbers per file
            
            if len(client_numbers) <= max_per_file:
                # Create single CSV
                csv_buffer = StringIO()
                writer = csv.writer(csv_buffer)
                
                # Write metadata
                writer.writerow(['Client Export Report'])
                writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
                writer.writerow(['Client Name', client_name])
                writer.writerow(['Total Numbers', len(client_numbers)])
                writer.writerow([])
                writer.writerow(['Phone Number', 'Local Number', 'Project', 'Date Assigned'])
                
                # Write data
                for item in client_numbers:
                    writer.writerow([
                        item.get('Number', ''),
                        item.get('LocalNumber', ''),
                        item.get('Project', ''),
                        item.get('DateAdded', '')
                    ])
                
                zip_file.writestr(f"{client_name}_numbers.csv", csv_buffer.getvalue())
            else:
                # Split into multiple files
                num_files = (len(client_numbers) + max_per_file - 1) // max_per_file
                
                for i in range(num_files):
                    start_idx = i * max_per_file
                    end_idx = min((i + 1) * max_per_file, len(client_numbers))
                    chunk = client_numbers[start_idx:end_idx]
                    
                    csv_buffer = StringIO()
                    writer = csv.writer(csv_buffer)
                    
                    # Write metadata
                    writer.writerow(['Client Export Report'])
                    writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
                    writer.writerow(['Client Name', client_name])
                    writer.writerow(['File', f"{i+1} of {num_files}"])
                    writer.writerow(['Numbers in this file', len(chunk)])
                    writer.writerow(['Total Numbers', len(client_numbers)])
                    writer.writerow([])
                    writer.writerow(['Phone Number', 'Local Number', 'Project', 'Date Assigned'])
                    
                    # Write chunk data
                    for item in chunk:
                        writer.writerow([
                            item.get('Number', ''),
                            item.get('LocalNumber', ''),
                            item.get('Project', ''),
                            item.get('DateAdded', '')
                        ])
                    
                    zip_file.writestr(f"{client_name}_numbers_part_{i+1}.csv", csv_buffer.getvalue())
            
            # Add a README file
            readme_content = f"""Client: {client_name}
Total Numbers: {len(client_numbers)}
Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

Files:
- CSV file(s) with all numbers
- Each file contains up to 50,000 numbers
- Format: Phone Number, Local Number, Project, Date Assigned
"""
            zip_file.writestr("README.txt", readme_content)
        
        zip_buffer.seek(0)
        
        filename = f"{client_name}_numbers_export_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
        
        return Response(
            zip_buffer.getvalue(),
            mimetype="application/zip",
            headers={
                "Content-disposition": f"attachment; filename={filename}",
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
        
    except Exception as e:
        print(f"Error exporting client ZIP: {e}")
        return f"Error exporting client data: {str(e)}", 500

@dashboard_bp.route('/export-all-clients')
def export_all_clients():
    """Export all clients' numbers in a single ZIP file"""
    try:
        clients = get_clients_list_simple()
        assigned = read_assigned_numbers_simple() or []
        
        if not clients:
            return "No clients found", 404
        
        # Create ZIP file in memory
        zip_buffer = BytesIO()
        
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            # Create summary file
            summary_buffer = StringIO()
            summary_writer = csv.writer(summary_buffer)
            summary_writer.writerow(['Client Summary Report'])
            summary_writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
            summary_writer.writerow(['Total Clients', len(clients)])
            summary_writer.writerow([])
            summary_writer.writerow(['Client Name', 'Number Count', 'Export File'])
            
            # Export each client
            for client in clients:
                client_name = client['name']
                client_count = client['count']
                
                # Filter numbers for this client
                client_numbers = []
                for item in assigned:
                    if item.get('Client', '').strip() == client_name:
                        client_numbers.append(item)
                
                if client_numbers:
                    # Create CSV for this client
                    csv_buffer = StringIO()
                    writer = csv.writer(csv_buffer)
                    
                    writer.writerow(['Client Export Report'])
                    writer.writerow(['Generated', datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
                    writer.writerow(['Client Name', client_name])
                    writer.writerow(['Total Numbers', len(client_numbers)])
                    writer.writerow([])
                    writer.writerow(['Phone Number', 'Local Number', 'Project', 'Date Assigned'])
                    
                    for item in client_numbers:
                        writer.writerow([
                            item.get('Number', ''),
                            item.get('LocalNumber', ''),
                            item.get('Project', ''),
                            item.get('DateAdded', '')
                        ])
                    
                    filename = f"{client_name.replace(' ', '_')}_numbers.csv"
                    zip_file.writestr(filename, csv_buffer.getvalue())
                    summary_writer.writerow([client_name, client_count, filename])
            
            zip_file.writestr("00_SUMMARY.csv", summary_buffer.getvalue())
        
        zip_buffer.seek(0)
        
        filename = f"all_clients_export_{datetime.now().strftime('%Y%m%d_%H%M')}.zip"
        
        return Response(
            zip_buffer.getvalue(),
            mimetype="application/zip",
            headers={
                "Content-disposition": f"attachment; filename={filename}",
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
        
    except Exception as e:
        print(f"Error exporting all clients: {e}")
        return f"Error exporting all clients: {str(e)}", 500

@dashboard_bp.route('/api/quick-scan-duplicates')
def quick_scan_duplicates():
    """Quick API endpoint to scan for duplicates"""
    try:
        duplicate_stats = get_duplicate_stats()
        
        return jsonify({
            'success': True,
            'stats': duplicate_stats,
            'message': f"Found {duplicate_stats['total_duplicate_numbers']} duplicate numbers" if duplicate_stats['total_duplicate_numbers'] > 0 else "No duplicates found"
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error scanning duplicates: {str(e)}'
        }), 500

@dashboard_bp.route('/api/dashboard-stats')
def dashboard_stats():
    """API endpoint to get dashboard statistics"""
    try:
        unassigned_numbers = read_unassigned_numbers() or []
        assigned_numbers = read_assigned_numbers() or []
        clients = get_client_stats()
        duplicate_stats = get_duplicate_stats()
        
        total_numbers = len(unassigned_numbers) + len(assigned_numbers)
        available_count = len(unassigned_numbers)
        assigned_count = len(assigned_numbers)
        
        # Get system health
        exports_dir = 'exports'
        has_exports = os.path.exists(exports_dir) and len(os.listdir(exports_dir)) > 0
        
        return jsonify({
            'success': True,
            'stats': {
                'total_numbers': total_numbers,
                'available_count': available_count,
                'assigned_count': assigned_count,
                'active_clients': len(clients),
                'duplicates': duplicate_stats,
                'system': {
                    'exports_available': has_exports,
                    'has_duplicates': duplicate_stats.get('has_duplicates', False),
                    'duplicate_warning': duplicate_stats.get('total_duplicate_numbers', 0) > 0
                }
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error getting dashboard stats: {str(e)}'
        }), 500

@dashboard_bp.route('/debug-counts')
def debug_counts():
    """Debug endpoint to check number counts"""
    unassigned = read_unassigned_numbers() or []
    assigned = read_assigned_numbers() or []
    
    return jsonify({
        'raw_counts': {
            'unassigned': len(unassigned),
            'assigned': len(assigned),
            'total_raw': len(unassigned) + len(assigned)
        },
        'clients_count': len(get_client_stats()),
        'duplicates': get_duplicate_stats()
    })
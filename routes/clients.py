# routes/clients.py
from flask import Blueprint, render_template, request, jsonify, send_file
from utils.database import get_clients_list, get_client_numbers, read_assigned_numbers, write_assigned_numbers, read_unassigned_numbers, write_unassigned_numbers, read_clients, write_clients, add_client_to_database
import csv
import os
import glob
from datetime import datetime, timedelta
from flask import current_app
import re  # Added for regex validation

clients_bp = Blueprint('clients', __name__)

def get_latest_client_report():
    """Get the latest client report file from the data folder"""
    try:
        # Pattern to match client report files
        pattern = os.path.join(current_app.config['DATA_FOLDER'], 'client_report_*.csv')
        report_files = glob.glob(pattern)
        
        if not report_files:
            return None
        
        # Get the latest file based on modification time
        latest_file = max(report_files, key=os.path.getmtime)
        return latest_file
    except Exception as e:
        print(f"Error finding latest client report: {e}")
        return None

def read_client_report_data():
    """Read data from the latest client report CSV file"""
    try:
        report_file = get_latest_client_report()
        if not report_file:
            return {}
        
        print(f"Reading client data from: {report_file}")
        client_data = {}
        
        with open(report_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                client_name = row.get('Client', '').strip()
                if not client_name:
                    continue
                
                # Extract date columns (all columns except 'Client' and 'Total')
                date_columns = [col for col in row.keys() if col not in ['Client', 'Total'] and col.strip()]
                
                if client_name not in client_data:
                    client_data[client_name] = {
                        'dates': date_columns,
                        'date_amounts': {},
                        'total': 0
                    }
                
                # Store amounts for each date
                for date in date_columns:
                    amount = row.get(date, '0').strip()
                    try:
                        amount_value = float(amount) if amount else 0
                        client_data[client_name]['date_amounts'][date] = amount_value
                    except ValueError:
                        client_data[client_name]['date_amounts'][date] = 0
                
                # Store total
                try:
                    total = row.get('Total', '0').strip()
                    client_data[client_name]['total'] = float(total) if total else 0
                except ValueError:
                    client_data[client_name]['total'] = 0
        
        return client_data
        
    except Exception as e:
        print(f"Error reading client report data: {e}")
        return {}

def get_client_project_summary(client_name):
    """Get project summary for a client"""
    try:
        client_numbers = get_client_numbers(client_name)
        
        if not client_numbers:
            return []
        
        # Group by project and count
        project_counts = {}
        for number in client_numbers:
            project = number.get('Project', 'Unknown')
            if project in project_counts:
                project_counts[project] += 1
            else:
                project_counts[project] = 1
        
        # Convert to list of dictionaries
        project_summary = [{'name': project, 'count': count} 
                          for project, count in project_counts.items()]
        
        # Sort by count descending
        project_summary.sort(key=lambda x: x['count'], reverse=True)
        
        return project_summary
        
    except Exception as e:
        print(f"Error generating project summary for {client_name}: {e}")
        return []

# ===== EXISTING ROUTES =====

@clients_bp.route('/clients')
def clients():
    try:
        print("Loading clients page...")
        
        # Get clients list first
        clients_list = get_clients_list()
        print(f"Found {len(clients_list)} clients")
        
        # Create a simplified clients data structure
        clients_data = {}
        
        # Only load numbers for display if there are not too many clients
        for client in clients_list[:50]:  # Limit to first 50 clients to prevent freezing
            client_name = client['name']
            try:
                client_numbers = get_client_numbers(client_name)
                project_summary = get_client_project_summary(client_name)
                
                # Only store basic info to avoid large data transfer
                clients_data[client_name] = {
                    'count': len(client_numbers),
                    'sample_numbers': client_numbers[:5],  # Only show first 5 numbers
                    'project_summary': project_summary  # Add project summary
                }
            except Exception as e:
                print(f"Error loading numbers for client {client_name}: {e}")
                clients_data[client_name] = {
                    'count': 0, 
                    'sample_numbers': [],
                    'project_summary': []
                }
        
        print("Successfully loaded clients data")
        return render_template('clients.html', clients_data=clients_data, clients_list=clients_list)
        
    except Exception as e:
        print(f"Error in clients route: {e}")
        return render_template('clients.html', clients_data={}, clients_list=[], error=str(e))

@clients_bp.route('/add-client', methods=['POST'])
def add_client():
    """Add a new client to the database"""
    client_name = request.form.get('clientName', '').strip()
    
    if not client_name:
        return jsonify({'success': False, 'message': 'Client name is required'})
    
    # Check if client already exists
    existing_clients = get_clients_list()
    if any(client['name'].lower() == client_name.lower() for client in existing_clients):
        return jsonify({'success': False, 'message': 'Client already exists'})
    
    # Validate client name (no special characters except basic ones)
    if not re.match(r'^[a-zA-Z0-9\s\-_&.()]+$', client_name):
        return jsonify({'success': False, 'message': 'Client name can only contain letters, numbers, spaces, hyphens, underscores, dots, parentheses, and ampersands'})
    
    # ACTUALLY CREATE THE CLIENT IN THE DATABASE
    try:
        # Use the database function to add client
        success, message = add_client_to_database(client_name)
        
        if success:
            print(f"✅ Client '{client_name}' added to clients.csv")
            return jsonify({
                'success': True, 
                'message': f'Client "{client_name}" created successfully! You can now assign numbers to this client.'
            })
        else:
            return jsonify({'success': False, 'message': message})
            
    except Exception as e:
        print(f"❌ Error creating client {client_name}: {e}")
        return jsonify({'success': False, 'message': f'Error creating client: {str(e)}'})

@clients_bp.route('/delete-client', methods=['POST'])
def delete_client():
    """Delete a client and move their numbers back to unassigned"""
    client_name = request.json.get('clientName', '').strip()
    
    if not client_name:
        return jsonify({'success': False, 'message': 'Client name is required'})
    
    try:
        # 1. Remove from assigned numbers and move numbers to unassigned
        assigned_numbers = read_assigned_numbers()
        client_numbers = [item for item in assigned_numbers if item['Client'] == client_name]
        updated_assigned = [item for item in assigned_numbers if item['Client'] != client_name]
        
        if client_numbers:
            unassigned_numbers = read_unassigned_numbers()
            
            for number in client_numbers:
                unassigned_numbers.append({
                    'Project': number['Project'],
                    'Number': number['Number'],
                    'DateAdded': datetime.now().strftime('%Y-%m-%d')
                })
            
            write_unassigned_numbers(unassigned_numbers)
        
        write_assigned_numbers(updated_assigned)
        
        # 2. Remove from clients.csv
        clients = read_clients()
        updated_clients = [c for c in clients if c.get('Client', '').strip() != client_name]
        
        if len(clients) != len(updated_clients):
            write_clients(updated_clients)
            print(f"✅ Client '{client_name}' removed from clients.csv")
        
        return jsonify({'success': True, 'message': f'Client "{client_name}" deleted successfully'})
        
    except Exception as e:
        print(f"❌ Error deleting client {client_name}: {e}")
        return jsonify({'success': False, 'message': f'Error deleting client: {str(e)}'})

@clients_bp.route('/remove-number-from-client', methods=['POST'])
def remove_number_from_client():
    """Remove a specific number from a client (move back to unassigned)"""
    client_name = request.json.get('clientName', '').strip()
    number = request.json.get('number', '').strip()
    
    if not client_name or not number:
        return jsonify({'success': False, 'message': 'Client name and number are required'})
    
    try:
        assigned_numbers = read_assigned_numbers()
        
        number_to_remove = None
        updated_assigned = []
        
        for item in assigned_numbers:
            if item['Client'] == client_name and item['Number'] == number:
                number_to_remove = item
            else:
                updated_assigned.append(item)
        
        if not number_to_remove:
            return jsonify({'success': False, 'message': 'Number not found for this client'})
        
        unassigned_numbers = read_unassigned_numbers()
        unassigned_numbers.append({
            'Project': number_to_remove['Project'],
            'Number': number_to_remove['Number'],
            'DateAdded': datetime.now().strftime('%Y-%m-%d')
        })
        
        write_unassigned_numbers(unassigned_numbers)
        write_assigned_numbers(updated_assigned)
        
        return jsonify({'success': True, 'message': f'Number removed from client "{client_name}"'})
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error removing number: {str(e)}'})

@clients_bp.route('/export-client/<client_name>')
def export_client(client_name):
    """Export all numbers for a client to CSV"""
    try:
        client_numbers = get_client_numbers(client_name)
        
        if not client_numbers:
            return jsonify({'success': False, 'message': 'No numbers found for this client'})
        
        # Create CSV file
        export_filename = f"{client_name}_numbers_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        with open(export_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Client', 'Number', 'Local Number', 'Range', 'Date Added'])
            for number in client_numbers:
                writer.writerow([
                    number['Client'],
                    number['Number'],
                    number['LocalNumber'],
                    number['Range'],
                    number['DateAdded']
                ])
        
        return send_file(export_path, as_attachment=True, download_name=export_filename)
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error exporting client data: {str(e)}'})

@clients_bp.route('/api/clients')
def api_clients():
    """API endpoint to get list of all clients (for AJAX/dropdowns)"""
    clients_list = get_clients_list()
    client_names = [client['name'] for client in clients_list]
    return jsonify(client_names)

@clients_bp.route('/api/client-numbers/<client_name>')
def api_client_numbers(client_name):
    """API endpoint to get numbers for a specific client (for AJAX loading)"""
    try:
        client_numbers = get_client_numbers(client_name)
        return jsonify({
            'success': True,
            'client_name': client_name,
            'numbers': client_numbers,
            'count': len(client_numbers)
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error loading numbers: {str(e)}'
        })

# ===== UPDATED ROUTES FOR DATE SUMMARY =====

@clients_bp.route('/api/client-date-summary/<client_name>')
def client_date_summary(client_name):
    """API endpoint to get date-wise amount summary for a client from report file"""
    try:
        # Read data from the latest client report
        report_data = read_client_report_data()
        
        if not report_data or client_name not in report_data:
            return jsonify({
                'success': True,
                'client_name': client_name,
                'dates': [],
                'date_amounts': {},
                'total_amount': 0
            })
        
        client_data = report_data[client_name]
        
        return jsonify({
            'success': True,
            'client_name': client_name,
            'dates': client_data['dates'],
            'date_amounts': client_data['date_amounts'],
            'total_amount': client_data['total']
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error generating date summary: {str(e)}'})

@clients_bp.route('/download-client-date-summary/<client_name>')
def download_client_date_summary(client_name):
    """Download date-wise amount summary as CSV in pivot format"""
    try:
        # Read data from the latest client report
        report_data = read_client_report_data()
        
        if not report_data or client_name not in report_data:
            return jsonify({'success': False, 'message': 'No data found for this client'})
        
        client_data = report_data[client_name]
        
        # Create CSV file with pivot format
        export_filename = f"{client_name}_date_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        with open(export_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Header row: Client, Date1, Date2, ..., Total
            header = ['Client'] + client_data['dates'] + ['Total']
            writer.writerow(header)
            
            # Data row: Client name, amount for each date, total
            row_data = [client_name]
            for date in client_data['dates']:
                amount = client_data['date_amounts'].get(date, 0)
                row_data.append(int(amount))
            row_data.append(int(client_data['total']))
            
            writer.writerow(row_data)
        
        return send_file(export_path, as_attachment=True, download_name=export_filename)
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error downloading date summary: {str(e)}'})

# ===== NEW ROUTE FOR PROJECT DOWNLOAD =====

@clients_bp.route('/download-project-numbers/<client_name>/<project_name>')
def download_project_numbers(client_name, project_name):
    """Download numbers for a specific project of a client"""
    try:
        client_numbers = get_client_numbers(client_name)
        
        if not client_numbers:
            return jsonify({'success': False, 'message': 'No numbers found for this client'})
        
        # Filter numbers by project
        project_numbers = [num for num in client_numbers if num.get('Project') == project_name]
        
        if not project_numbers:
            return jsonify({'success': False, 'message': f'No numbers found for project "{project_name}"'})
        
        # Create CSV file
        export_filename = f"{client_name}_{project_name}_numbers_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        export_path = os.path.join(current_app.config['EXPORT_FOLDER'], export_filename)
        
        with open(export_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Project', 'Number'])
            for number in project_numbers:
                writer.writerow([
                    number['Project'],
                    number['Number']
                ])
        
        return send_file(export_path, as_attachment=True, download_name=export_filename)
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error downloading project numbers: {str(e)}'})

# ===== EXISTING REPORT ROUTES =====

@clients_bp.route('/client-daily-report/<client_name>')
def client_daily_report(client_name):
    """Simple daily report - basic version to prevent freezing"""
    try:
        client_numbers = get_client_numbers(client_name)
        
        if not client_numbers:
            return jsonify({'success': False, 'message': 'No numbers found for this client'})
        
        # Simple report with just client info
        report_filename = f"{client_name}_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        report_path = os.path.join(current_app.config['EXPORT_FOLDER'], report_filename)
        
        with open(report_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow([f'Client Report - {client_name}'])
            writer.writerow([f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'])
            writer.writerow([f'Total numbers: {len(client_numbers)}'])
            writer.writerow([])
            writer.writerow(['Number', 'Project', 'Local Number', 'Date Added'])
            
            for number in client_numbers:
                writer.writerow([
                    number['Number'],
                    number['Project'],
                    number['LocalNumber'],
                    number['DateAdded']
                ])
        
        return send_file(report_path, as_attachment=True, download_name=report_filename)
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error generating report: {str(e)}'})

# Remove the heavy all-clients-daily-report for now
@clients_bp.route('/all-clients-daily-report')
def all_clients_daily_report():
    return jsonify({
        'success': False, 
        'message': 'This feature is temporarily disabled to improve performance'
    })

@clients_bp.route('/api/client-transaction-summary/<client_name>')
def client_transaction_summary(client_name):
    """Simple transaction summary - basic version"""
    try:
        client_numbers = get_client_numbers(client_name)
        
        if not client_numbers:
            return jsonify({'success': False, 'message': 'No numbers found for this client'})
        
        # Return basic client info without transaction processing
        return jsonify({
            'success': True,
            'client_name': client_name,
            'number_count': len(client_numbers),
            'numbers_sample': client_numbers[:10]  # Only return first 10 numbers
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error getting client summary: {str(e)}'})
# routes/summary.py
from flask import Blueprint, render_template, Response
import csv
import io
from utils.database import read_assigned_numbers

summary_bp = Blueprint('summary', __name__)

@summary_bp.route('/summary')
def summary():
    assigned_numbers = read_assigned_numbers()
    return render_template('summary.html', summary_data=assigned_numbers)

@summary_bp.route('/download-summary-csv')
def download_summary_csv():
    # Get the assigned numbers data
    assigned_numbers = read_assigned_numbers()
    
    if not assigned_numbers:
        # Return empty CSV if no data
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(['Client', 'Number', 'LocalNumber', 'Range', 'DateAdded'])
        output.seek(0)
    else:
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Write header row
        writer.writerow(['Client', 'Number', 'LocalNumber', 'Range', 'DateAdded'])
        
        # Write data rows
        for item in assigned_numbers:
            writer.writerow([
                item.get('Client', ''),
                item.get('Number', ''),
                item.get('LocalNumber', ''),
                item.get('Range', ''),
                item.get('DateAdded', '')
            ])
        
        output.seek(0)
    
    # Create and return CSV response
    return Response(
        output,
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=number_assignments_summary.csv",
            "Content-Type": "text/csv; charset=utf-8"
        }
    )
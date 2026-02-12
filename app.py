# app.py
from flask import Flask, send_file, jsonify
import os
import urllib.request
import json
from utils.database import ensure_data_files

def create_app():
    app = Flask(__name__)
    
    # Configuration
    app.config['SECRET_KEY'] = 'your-secret-key-here'
    app.config['UPLOAD_FOLDER'] = 'uploads'
    app.config['EXPORT_FOLDER'] = 'exports'
    app.config['DATA_FOLDER'] = 'data'
    
    # Ensure folders exist
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['EXPORT_FOLDER'], exist_ok=True)
    os.makedirs(app.config['DATA_FOLDER'], exist_ok=True)
    
    # Ensure data files exist
    ensure_data_files()
    
    # Import and register blueprints
    from routes.dashboard import dashboard_bp
    from routes.assign import assign_bp
    from routes.upload import upload_bp
    from routes.clients import clients_bp
    from routes.summary import summary_bp
    from routes.reports import reports_bp
    from routes.delete import delete_bp
    from routes.duplicate_management import duplicate_bp
    
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(assign_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(clients_bp)
    app.register_blueprint(summary_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(delete_bp)
    app.register_blueprint(duplicate_bp)
    
    # File download route
    @app.route('/download/<filename>')
    def download_file(filename):
        try:
            # Try data folder first
            data_path = os.path.join(app.config['DATA_FOLDER'], filename)
            if os.path.exists(data_path):
                return send_file(data_path, as_attachment=True, download_name=filename)
            
            # Fallback to export folder
            export_path = os.path.join(app.config['EXPORT_FOLDER'], filename)
            if os.path.exists(export_path):
                return send_file(export_path, as_attachment=True, download_name=filename)
            
            # Try uploads folder
            upload_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            if os.path.exists(upload_path):
                return send_file(upload_path, as_attachment=True, download_name=filename)
            
            return f"File not found: {filename}", 404
        except Exception as e:
            return f"Error downloading file: {str(e)}", 404
    
    # API routes for clients
    @app.route('/api/clients')
    def api_clients():
        from utils.database import get_clients_list
        clients = get_clients_list()
        client_names = [client['name'] for client in clients]
        return jsonify(client_names)
    
    # API route for range availability
    @app.route('/api/range-availability')
    def api_range_availability():
        from utils.database import get_range_summary
        range_summary = get_range_summary()
        
        availability_data = {}
        for range_name, info in range_summary.items():
            availability_data[range_name] = {
                'available': info['available'],
                'total': info['total'],
                'assigned': info['assigned']
            }
        
        return jsonify(availability_data)
    
    # Debug route to check actual counts
    @app.route('/debug-stats')
    def debug_stats():
        from utils.database import read_unassigned_numbers, read_assigned_numbers, get_range_summary
        unassigned = read_unassigned_numbers()
        assigned = read_assigned_numbers()
        range_summary = get_range_summary()
        
        return jsonify({
            'unassigned_count': len(unassigned),
            'assigned_count': len(assigned),
            'total_numbers': len(unassigned) + len(assigned),
            'range_summary': range_summary
        })
    
    return app

def get_public_ip():
    """Get public IP using built-in libraries"""
    try:
        with urllib.request.urlopen('http://httpbin.org/ip', timeout=5) as response:
            data = json.loads(response.read())
            return data.get('origin', 'Unknown')
    except:
        return 'Unknown'

if __name__ == '__main__':
    app = create_app()
    
    # Display access information
    print(f"\n{'='*50}")
    print(f"🚀 Number Manager is running!")
    print(f"{'='*50}")
    print(f"📍 Local access:    http://localhost:5000")
    print(f"🌐 Network access:  http://10.63.58.128:5000")
    
    # Try to get public IP (for information)
    public_ip = get_public_ip()
    if public_ip != 'Unknown':
        print(f"🌍 Your public IP:  {public_ip}")
        print(f"💡 If you setup port forwarding, use: http://{public_ip}:5000")
    
    print(f"\n📱 To access from your mobile:")
    print(f"   1. Make sure mobile is connected to same hotspot")
    print(f"   2. Open browser and go to: http://10.63.58.128:5000")
    print(f"{'='*50}")
    print(f"🔄 Starting server...\n")
    
    # Start Flask app
    app.run(debug=True, host='0.0.0.0', port=5001)

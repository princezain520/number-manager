# utils/database.py
import json
import os
import csv
from datetime import datetime
import re
from collections import defaultdict

# File paths
DATA_FOLDER = 'data'
UNASSIGNED_FILE = os.path.join(DATA_FOLDER, 'unassigned_numbers.csv')
ASSIGNED_FILE = os.path.join(DATA_FOLDER, 'assigned_numbers.csv')
CLIENTS_FILE = os.path.join(DATA_FOLDER, 'clients.csv')

# ===== COUNTRY CODE CONFIGURATION =====
# Country code configuration for local number processing
COUNTRY_CODE_CONFIG = {
    # Format: 'project_name': {'country_code': 'XX', 'remove_digits': N}
    'jazz_add': {'country_code': '92', 'remove_digits': 2},
    'robi_add': {'country_code': '880', 'remove_digits': 3},
    'banglalink_add': {'country_code': '880', 'remove_digits': 3},
    'ufone_add': {'country_code': '92', 'remove_digits': 2},
    'telenor_comm': {'country_code': '92', 'remove_digits': 2},
    'xl_axiata_add': {'country_code': '62', 'remove_digits': 2},
    'tigo_add': {'country_code': '504', 'remove_digits': 3},
    'globe_add': {'country_code': '63', 'remove_digits': 2},
    'nurs_virt': {'country_code': '996', 'remove_digits': 3},
}

def add_project_config(project_name, country_code, remove_digits):
    """Add or update project configuration for country code removal"""
    COUNTRY_CODE_CONFIG[project_name] = {
        'country_code': country_code,
        'remove_digits': remove_digits
    }
    return True
# ===== END OF CONFIGURATION =====

def ensure_data_folder():
    """Ensure data folder exists"""
    if not os.path.exists(DATA_FOLDER):
        os.makedirs(DATA_FOLDER)

def ensure_data_files():
    """Ensure all data files exist and are initialized properly"""
    ensure_data_folder()
    
    # Initialize unassigned numbers file if it doesn't exist
    if not os.path.exists(UNASSIGNED_FILE):
        with open(UNASSIGNED_FILE, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Project', 'Number', 'DateAdded'])
    
    # Initialize assigned numbers file if it doesn't exist
    if not os.path.exists(ASSIGNED_FILE):
        with open(ASSIGNED_FILE, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Client', 'Project', 'Number', 'LocalNumber', 'DateAdded', 'Range'])
    
    # Initialize clients file if it doesn't exist - CORRECTED STRUCTURE
    if not os.path.exists(CLIENTS_FILE):
        with open(CLIENTS_FILE, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Client', 'DateCreated'])  # Changed from ['name', 'count']

# ===== NEW SIMPLIFIED READING/WRITING FUNCTIONS =====

def read_unassigned_numbers_simple():
    """Read unassigned numbers from CSV - Simplified version"""
    try:
        if not os.path.exists(UNASSIGNED_FILE):
            return []
        
        with open(UNASSIGNED_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            return [row for row in reader if row.get('Number', '').strip()]
    except Exception as e:
        print(f"Error reading unassigned numbers: {e}")
        return []

def read_assigned_numbers_simple():
    """Read assigned numbers from CSV - Simplified version"""
    try:
        if not os.path.exists(ASSIGNED_FILE):
            return []
        
        with open(ASSIGNED_FILE, 'r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            return [row for row in reader if row.get('Number', '').strip()]
    except Exception as e:
        print(f"Error reading assigned numbers: {e}")
        return []

def write_unassigned_numbers_simple(data):
    """Write unassigned numbers to CSV - Simplified version"""
    try:
        with open(UNASSIGNED_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['Project', 'Number', 'DateAdded'])
            writer.writeheader()
            writer.writerows(data)
        return True
    except Exception as e:
        print(f"Error writing unassigned numbers: {e}")
        return False

def write_assigned_numbers_simple(data):
    """Write assigned numbers to CSV - Simplified version"""
    try:
        with open(ASSIGNED_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['Client', 'Project', 'Number', 'LocalNumber', 'DateAdded', 'Range'])
            writer.writeheader()
            writer.writerows(data)
        return True
    except Exception as e:
        print(f"Error writing assigned numbers: {e}")
        return False

def get_clients_list_simple():
    """Get list of clients with their number counts - Simplified version"""
    assigned = read_assigned_numbers()
    
    # Count numbers per client
    client_counts = defaultdict(int)
    for item in assigned:
        client = item.get('Client', '').strip()
        if client:
            client_counts[client] += 1
    
    # Convert to list of dictionaries
    clients = []
    for client, count in sorted(client_counts.items()):
        if count > 0:  # Only include clients with numbers
            clients.append({
                'name': client,
                'count': count
            })
    
    return clients

def get_range_summary_simple():
    """Get summary of numbers by prefix range - Simplified version"""
    unassigned = read_unassigned_numbers()
    assigned = read_assigned_numbers()
    
    # Combine all numbers
    all_numbers = []
    for item in unassigned:
        number = str(item.get('Number', '')).strip()
        if number:
            all_numbers.append({'number': number, 'status': 'available'})
    
    for item in assigned:
        number = str(item.get('Number', '')).strip()
        if number:
            all_numbers.append({'number': number, 'status': 'assigned'})
    
    if not all_numbers:
        return {}
    
    # Group by prefix (first 3 digits)
    range_summary = {}
    for item in all_numbers:
        number = item['number']
        if len(number) >= 3:
            prefix = number[:3]
            range_name = f"{prefix}XXX"
        else:
            prefix = "Other"
            range_name = "Other"
        
        if range_name not in range_summary:
            range_summary[range_name] = {
                'total': 0,
                'available': 0,
                'assigned': 0
            }
        
        range_summary[range_name]['total'] += 1
        
        if item['status'] == 'available':
            range_summary[range_name]['available'] += 1
        else:
            range_summary[range_name]['assigned'] += 1
    
    return range_summary

def backup_data_files_simple():
    """Create backup of data files - Simplified version"""
    try:
        backup_dir = os.path.join('exports', 'backups')
        os.makedirs(backup_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_files = []
        
        for filepath in [UNASSIGNED_FILE, ASSIGNED_FILE]:
            if os.path.exists(filepath):
                filename = os.path.basename(filepath)
                backup_name = f"backup_{timestamp}_{filename}"
                backup_path = os.path.join(backup_dir, backup_name)
                
                import shutil
                shutil.copy2(filepath, backup_path)
                backup_files.append(backup_name)
        
        return backup_files
    except Exception as e:
        print(f"Error creating backup: {e}")
        return []

# ===== ORIGINAL FUNCTIONS (PRESERVED) =====

def read_unassigned_numbers():
    """Read unassigned numbers from CSV file"""
    ensure_data_folder()
    if os.path.exists(UNASSIGNED_FILE):
        try:
            with open(UNASSIGNED_FILE, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                return list(reader)
        except (csv.Error, FileNotFoundError, Exception):
            return []
    return []

def write_unassigned_numbers(data):
    """Write unassigned numbers to CSV file"""
    ensure_data_folder()
    fieldnames = ['Project', 'Number', 'DateAdded']
    
    with open(UNASSIGNED_FILE, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        if data:
            writer.writerows(data)

def read_assigned_numbers():
    """Read assigned numbers from CSV file"""
    ensure_data_folder()
    if os.path.exists(ASSIGNED_FILE):
        try:
            with open(ASSIGNED_FILE, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                return list(reader)
        except (csv.Error, FileNotFoundError, Exception):
            return []
    return []

def write_assigned_numbers(data):
    """Write assigned numbers to CSV file"""
    ensure_data_folder()
    fieldnames = ['Client', 'Project', 'Number', 'LocalNumber', 'DateAdded', 'Range']
    
    with open(ASSIGNED_FILE, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        if data:
            writer.writerows(data)

def read_clients():
    """Read clients from CSV file - UPDATED"""
    ensure_data_folder()
    if os.path.exists(CLIENTS_FILE):
        try:
            with open(CLIENTS_FILE, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                clients = []
                for row in reader:
                    # Check if we have old format ['name', 'count'] or new format ['Client', 'DateCreated']
                    if 'Client' in row:
                        client_name = row['Client'].strip()
                        date_created = row.get('DateCreated', datetime.now().strftime('%Y-%m-%d'))
                    elif 'name' in row:  # Support old format for migration
                        client_name = row['name'].strip()
                        date_created = datetime.now().strftime('%Y-%m-%d')
                    else:
                        continue
                    
                    if client_name:
                        clients.append({
                            'Client': client_name,
                            'DateCreated': date_created
                        })
                return clients
        except (csv.Error, FileNotFoundError, Exception) as e:
            print(f"Error reading clients: {e}")
            return []
    return []

def write_clients(data):
    """Write clients to CSV file - UPDATED"""
    ensure_data_folder()
    fieldnames = ['Client', 'DateCreated']  # Changed from ['name', 'count']
    
    with open(CLIENTS_FILE, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        if data:
            writer.writerows(data)

def get_clients_list():
    """Get list of all clients with their number counts - UPDATED"""
    # First, read from clients.csv
    clients_from_file = read_clients()
    
    # Get assigned numbers to count numbers per client
    assigned_numbers = read_assigned_numbers()
    
    # Create a dictionary to count numbers per client
    client_counts = {}
    for item in assigned_numbers:
        client_name = item.get('Client', '')
        if client_name:
            if client_name not in client_counts:
                client_counts[client_name] = 0
            client_counts[client_name] += 1
    
    # Combine clients from file with their counts
    clients = []
    for client_data in clients_from_file:
        client_name = client_data.get('Client', '')
        if client_name:
            clients.append({
                'name': client_name,
                'count': client_counts.get(client_name, 0),
                'date_created': client_data.get('DateCreated', '')
            })
    
    # Also include clients that have numbers assigned but aren't in clients.csv
    # (for backward compatibility)
    for client_name in client_counts:
        if not any(c['name'] == client_name for c in clients):
            clients.append({
                'name': client_name,
                'count': client_counts[client_name],
                'date_created': datetime.now().strftime('%Y-%m-%d')
            })
    
    # Sort alphabetically by name
    return sorted(clients, key=lambda x: x['name'].lower())

def add_client_to_database(client_name):
    """Add a new client to the clients database"""
    try:
        # Read existing clients
        clients = read_clients()
        
        # Check if client already exists
        if any(client['Client'].lower() == client_name.lower() for client in clients):
            return False, "Client already exists"
        
        # Add new client
        new_client = {
            'Client': client_name,
            'DateCreated': datetime.now().strftime('%Y-%m-%d')
        }
        clients.append(new_client)
        
        # Write back to file
        write_clients(clients)
        
        return True, f"Client '{client_name}' added successfully"
        
    except Exception as e:
        return False, f"Error adding client: {str(e)}"

def get_client_numbers(client_name):
    """Get all numbers assigned to a specific client"""
    assigned_numbers = read_assigned_numbers()
    return [item for item in assigned_numbers if item.get('Client') == client_name]

def get_range_summary():
    """Get summary of numbers by range"""
    unassigned_numbers = read_unassigned_numbers()
    assigned_numbers = read_assigned_numbers()
    
    range_summary = {}
    
    # Process unassigned numbers
    for item in unassigned_numbers:
        range_name = item.get('Project', 'unknown')
        if range_name not in range_summary:
            range_summary[range_name] = {'total': 0, 'assigned': 0, 'available': 0}
        range_summary[range_name]['total'] += 1
        range_summary[range_name]['available'] += 1
    
    # Process assigned numbers
    for item in assigned_numbers:
        range_name = item.get('Project', 'unknown')
        if range_name not in range_summary:
            range_summary[range_name] = {'total': 0, 'assigned': 0, 'available': 0}
        range_summary[range_name]['total'] += 1
        range_summary[range_name]['assigned'] += 1
        range_summary[range_name]['available'] = range_summary[range_name]['total'] - range_summary[range_name]['assigned']
    
    return range_summary

def clean_phone_number(number):
    """
    Clean phone number by removing non-digit characters
    """
    if not number:
        return ""
    
    if isinstance(number, (int, float)):
        number = str(int(number))
    
    # Remove all non-digit characters
    cleaned = re.sub(r'\D', '', str(number))
    
    # Remove leading zeros if present
    cleaned = cleaned.lstrip('0')
    
    return cleaned

def detect_range_from_number(number):
    """
    Detect the range/project based on number prefixes for categorization
    Used during upload and assignment
    """
    if not number:
        return "unknown"
    
    # Convert to string and clean
    num_str = clean_phone_number(number)
    
    # Range detection rules for upload/assignment
    if num_str.startswith('9230') or num_str.startswith('92301') or num_str.startswith('92302'):
        return "jazz_add"
    elif num_str.startswith('8801') or num_str.startswith('8802') or num_str.startswith('8803') or \
         num_str.startswith('8804') or num_str.startswith('8805') or num_str.startswith('8806') or \
         num_str.startswith('8807') or num_str.startswith('8808') or num_str.startswith('8809'):
        return "robi_add"
    elif num_str.startswith('88019'):
        return "banglalink_add"
    elif num_str.startswith('9233'):
        return "ufone_add"
    elif num_str.startswith('9234'):
        return "telenor_comm"
    elif num_str.startswith('62'):
        return "xl_axiata_add"
    elif num_str.startswith('504'):
        return "tigo_add"
    elif num_str.startswith('63'):
        return "globe_add"
    elif num_str.startswith('996'):
        return "nurs_virt"
    else:
        return "unknown"

def detect_and_remove_country_code(number_str):
    """
    Automatically detect and remove country code for unknown projects
    """
    if not number_str:
        return number_str
    
    # Comprehensive list of country codes (code: digits_to_remove)
    known_codes = {
        '1': 1,    # USA/Canada
        '7': 1,    # Russia/Kazakhstan
        '20': 2,   # Egypt
        '27': 2,   # South Africa
        '30': 2,   # Greece
        '31': 2,   # Netherlands
        '32': 2,   # Belgium
        '33': 2,   # France
        '34': 2,   # Spain
        '36': 2,   # Hungary
        '39': 2,   # Italy
        '40': 2,   # Romania
        '41': 2,   # Switzerland
        '43': 2,   # Austria
        '44': 2,   # UK
        '45': 2,   # Denmark
        '46': 2,   # Sweden
        '47': 2,   # Norway
        '48': 2,   # Poland
        '49': 2,   # Germany
        '51': 2,   # Peru
        '52': 2,   # Mexico
        '53': 2,   # Cuba
        '54': 2,   # Argentina
        '55': 2,   # Brazil
        '56': 2,   # Chile
        '57': 2,   # Colombia
        '58': 2,   # Venezuela
        '60': 2,   # Malaysia
        '61': 2,   # Australia
        '62': 2,   # Indonesia
        '63': 2,   # Philippines
        '64': 2,   # New Zealand
        '65': 2,   # Singapore
        '66': 2,   # Thailand
        '81': 2,   # Japan
        '82': 2,   # South Korea
        '84': 2,   # Vietnam
        '86': 2,   # China
        '90': 2,   # Turkey
        '91': 2,   # India
        '92': 2,   # Pakistan
        '93': 2,   # Afghanistan
        '94': 2,   # Sri Lanka
        '95': 2,   # Myanmar
        '98': 2,   # Iran
        '212': 3,  # Morocco
        '213': 3,  # Algeria
        '216': 3,  # Tunisia
        '218': 3,  # Libya
        '220': 3,  # Gambia
        '221': 3,  # Senegal
        '222': 3,  # Mauritania
        '223': 3,  # Mali
        '224': 3,  # Guinea
        '225': 3,  # Ivory Coast
        '226': 3,  # Burkina Faso
        '227': 3,  # Niger
        '228': 3,  # Togo
        '229': 3,  # Benin
        '230': 3,  # Mauritius
        '231': 3,  # Liberia
        '232': 3,  # Sierra Leone
        '233': 3,  # Ghana
        '234': 3,  # Nigeria
        '235': 3,  # Chad
        '236': 3,  # Central African Republic
        '237': 3,  # Cameroon
        '238': 3,  # Cape Verde
        '239': 3,  # Sao Tome and Principe
        '240': 3,  # Equatorial Guinea
        '241': 3,  # Gabon
        '242': 3,  # Republic of the Congo
        '243': 3,  # Democratic Republic of the Congo
        '244': 3,  # Angola
        '245': 3,  # Guinea-Bissau
        '246': 3,  # British Indian Ocean Territory
        '247': 3,  # Ascension Island
        '248': 3,  # Seychelles
        '249': 3,  # Sudan
        '250': 3,  # Rwanda
        '251': 3,  # Ethiopia
        '252': 3,  # Somalia
        '253': 3,  # Djibouti
        '254': 3,  # Kenya
        '255': 3,  # Tanzania
        '256': 3,  # Uganda
        '257': 3,  # Burundi
        '258': 3,  # Mozambique
        '260': 3,  # Zambia
        '261': 3,  # Madagascar
        '262': 3,  # Réunion
        '263': 3,  # Zimbabwe
        '264': 3,  # Namibia
        '265': 3,  # Malawi
        '266': 3,  # Lesotho
        '267': 3,  # Botswana
        '268': 3,  # Swaziland
        '269': 3,  # Comoros
        '290': 3,  # Saint Helena
        '291': 3,  # Eritrea
        '297': 3,  # Aruba
        '298': 3,  # Faroe Islands
        '299': 3,  # Greenland
        '350': 3,  # Gibraltar
        '351': 3,  # Portugal
        '352': 3,  # Luxembourg
        '353': 3,  # Ireland
        '354': 3,  # Iceland
        '355': 3,  # Albania
        '356': 3,  # Malta
        '357': 3,  # Cyprus
        '358': 3,  # Finland
        '359': 3,  # Bulgaria
        '370': 3,  # Lithuania
        '371': 3,  # Latvia
        '372': 3,  # Estonia
        '373': 3,  # Moldova
        '374': 3,  # Armenia
        '375': 3,  # Belarus
        '376': 3,  # Andorra
        '377': 3,  # Monaco
        '378': 3,  # San Marino
        '379': 3,  # Vatican City
        '380': 3,  # Ukraine
        '381': 3,  # Serbia
        '382': 3,  # Montenegro
        '383': 3,  # Kosovo
        '385': 3,  # Croatia
        '386': 3,  # Slovenia
        '387': 3,  # Bosnia and Herzegovina
        '389': 3,  # North Macedonia
        '420': 3,  # Czech Republic
        '421': 3,  # Slovakia
        '423': 3,  # Liechtenstein
        '500': 3,  # Falkland Islands
        '501': 3,  # Belize
        '502': 3,  # Guatemala
        '503': 3,  # El Salvador
        '504': 3,  # Honduras
        '505': 3,  # Nicaragua
        '506': 3,  # Costa Rica
        '507': 3,  # Panama
        '508': 3,  # Saint Pierre and Miquelon
        '509': 3,  # Haiti
        '590': 3,  # Guadeloupe
        '591': 3,  # Bolivia
        '592': 3,  # Guyana
        '593': 3,  # Ecuador
        '594': 3,  # French Guiana
        '595': 3,  # Paraguay
        '596': 3,  # Martinique
        '597': 3,  # Suriname
        '598': 3,  # Uruguay
        '599': 3,  # Caribbean Netherlands
        '670': 3,  # East Timor
        '672': 3,  # Australian External Territories
        '673': 3,  # Brunei
        '674': 3,  # Nauru
        '675': 3,  # Papua New Guinea
        '676': 3,  # Tonga
        '677': 3,  # Solomon Islands
        '678': 3,  # Vanuatu
        '679': 3,  # Fiji
        '680': 3,  # Palau
        '681': 3,  # Wallis and Futuna
        '682': 3,  # Cook Islands
        '683': 3,  # Niue
        '685': 3,  # Samoa
        '686': 3,  # Kiribati
        '687': 3,  # New Caledonia
        '688': 3,  # Tuvalu
        '689': 3,  # French Polynesia
        '690': 3,  # Tokelau
        '691': 3,  # Micronesia
        '692': 3,  # Marshall Islands
        '850': 3,  # North Korea
        '852': 3,  # Hong Kong
        '853': 3,  # Macau
        '855': 3,  # Cambodia
        '856': 3,  # Laos
        '880': 3,  # Bangladesh
        '886': 3,  # Taiwan
        '960': 3,  # Maldives
        '961': 3,  # Lebanon
        '962': 3,  # Jordan
        '963': 3,  # Syria
        '964': 3,  # Iraq
        '965': 3,  # Kuwait
        '966': 3,  # Saudi Arabia
        '967': 3,  # Yemen
        '968': 3,  # Oman
        '970': 3,  # Palestine
        '971': 3,  # United Arab Emirates
        '972': 3,  # Israel
        '973': 3,  # Bahrain
        '974': 3,  # Qatar
        '975': 3,  # Bhutan
        '976': 3,  # Mongolia
        '977': 3,  # Nepal
        '992': 3,  # Tajikistan
        '993': 3,  # Turkmenistan
        '994': 3,  # Azerbaijan
        '995': 3,  # Georgia
        '996': 3,  # Kyrgyzstan
        '998': 3,  # Uzbekistan
    }
    
    # Try to find the best matching country code
    for code, remove_length in sorted(known_codes.items(), key=lambda x: len(x[0]), reverse=True):
        if number_str.startswith(code):
            # Check if remaining number looks reasonable (not too short)
            remaining = number_str[len(code):]
            if len(remaining) >= 7:  # Minimum length for a local number
                return remaining
    
    # If no match found, return original
    return number_str

def process_local_number(number, project):
    """
    Process local number using configuration-based rules
    """
    if not number:
        return ""
    
    # Convert to string and clean
    num_str = clean_phone_number(number)
    
    # Use configuration if available
    if project in COUNTRY_CODE_CONFIG:
        config = COUNTRY_CODE_CONFIG[project]
        if num_str.startswith(config['country_code']):
            return num_str[config['remove_digits']:]
    
    # Fallback to automatic detection for unknown projects
    return detect_and_remove_country_code(num_str)

def allowed_file(filename):
    """Check if file extension is allowed"""
    allowed_extensions = {'csv', 'xlsx', 'xls', 'txt'}
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in allowed_extensions

def export_numbers_to_file(numbers, filename):
    """Export numbers to a text file"""
    ensure_data_folder()
    file_path = os.path.join('exports', filename)
    
    # Ensure exports directory exists
    os.makedirs('exports', exist_ok=True)
    
    with open(file_path, 'w', encoding='utf-8') as f:
        for number in numbers:
            f.write(f"{number}\n")
    
    return file_path

def import_numbers_from_file(file_path):
    """Import numbers from a text file"""
    numbers = []
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                number = line.strip()
                if number:
                    numbers.append(number)
    except Exception:
        # Try with different encoding if utf-8 fails
        with open(file_path, 'r', encoding='latin-1') as f:
            for line in f:
                number = line.strip()
                if number:
                    numbers.append(number)
    
    return numbers

def get_client_summary():
    """Get summary of all clients and their numbers"""
    assigned_numbers = read_assigned_numbers()
    clients_summary = {}
    
    for item in assigned_numbers:
        client_name = item.get('Client', '')
        if not client_name:
            continue
            
        if client_name not in clients_summary:
            clients_summary[client_name] = {
                'total_numbers': 0,
                'ranges': {},
                'numbers': []
            }
        
        clients_summary[client_name]['total_numbers'] += 1
        clients_summary[client_name]['numbers'].append(item)
        
        # Count by range
        range_name = item.get('Project', 'unknown')
        if range_name not in clients_summary[client_name]['ranges']:
            clients_summary[client_name]['ranges'][range_name] = 0
        clients_summary[client_name]['ranges'][range_name] += 1
    
    return clients_summary

def get_available_numbers_by_range(range_name):
    """Get available numbers for a specific range"""
    unassigned_numbers = read_unassigned_numbers()
    return [item for item in unassigned_numbers if item.get('Project') == range_name]

def assign_numbers_to_client(client_name, range_name, count):
    """Assign numbers from a range to a client"""
    unassigned_numbers = read_unassigned_numbers()
    assigned_numbers = read_assigned_numbers()
    
    # Find available numbers in the specified range
    available_numbers = [item for item in unassigned_numbers if item.get('Project') == range_name]
    
    if len(available_numbers) < count:
        return False, f"Only {len(available_numbers)} numbers available in {range_name}"
    
    # Take the first 'count' numbers
    numbers_to_assign = available_numbers[:count]
    
    # Process assignment
    today_str = datetime.now().strftime('%Y-%m-%d')
    assigned_list = []
    
    for number_item in numbers_to_assign:
        raw_num = number_item.get('Number', '')
        local_num = process_local_number(raw_num, range_name)
        
        assigned_list.append({
            'Client': client_name,
            'Project': range_name,
            'Number': raw_num,
            'LocalNumber': local_num,
            'DateAdded': today_str,
            'Range': range_name
        })
    
    # Update databases
    updated_unassigned = [item for item in unassigned_numbers if item not in numbers_to_assign]
    updated_assigned = assigned_numbers + assigned_list
    
    write_unassigned_numbers(updated_unassigned)
    write_assigned_numbers(updated_assigned)
    
    # Ensure client exists in clients database
    add_client_to_database(client_name)
    
    return True, assigned_list

def update_clients_file():
    """Update the clients CSV file based on current assignments - DEPRECATED"""
    # This function is no longer needed as we maintain clients separately
    print("Note: update_clients_file() is deprecated")

def remove_number_assignment(client_name, number):
    """Remove a number assignment from a client"""
    assigned_numbers = read_assigned_numbers()
    unassigned_numbers = read_unassigned_numbers()
    
    # Find the number to remove
    number_to_remove = None
    updated_assigned = []
    
    for item in assigned_numbers:
        if item.get('Client') == client_name and item.get('Number') == number:
            number_to_remove = item
        else:
            updated_assigned.append(item)
    
    if not number_to_remove:
        return False, "Number not found for this client"
    
    # Add back to unassigned
    unassigned_numbers.append({
        'Project': number_to_remove.get('Project', 'unknown'),
        'Number': number_to_remove.get('Number', ''),
        'DateAdded': datetime.now().strftime('%Y-%m-%d')
    })
    
    write_unassigned_numbers(unassigned_numbers)
    write_assigned_numbers(updated_assigned)
    
    return True, "Number removed successfully"

def get_system_stats():
    """Get overall system statistics"""
    unassigned_numbers = read_unassigned_numbers()
    assigned_numbers = read_assigned_numbers()
    clients = get_clients_list()
    range_summary = get_range_summary()
    
    return {
        'total_numbers': len(unassigned_numbers) + len(assigned_numbers),
        'unassigned_count': len(unassigned_numbers),
        'assigned_count': len(assigned_numbers),
        'clients_count': len(clients),
        'ranges_count': len(range_summary),
        'range_summary': range_summary,
        'clients': clients
    }

def add_numbers_to_unassigned(numbers, project_name):
    """Add multiple numbers to unassigned list"""
    unassigned_numbers = read_unassigned_numbers()
    today_str = datetime.now().strftime('%Y-%m-%d')
    
    for number in numbers:
        if number.strip():  # Only add non-empty numbers
            unassigned_numbers.append({
                'Project': project_name,
                'Number': number.strip(),
                'DateAdded': today_str
            })
    
    write_unassigned_numbers(unassigned_numbers)
    return len(numbers)

# ===== DUPLICATE CLEANUP FUNCTIONS =====

def cleanup_duplicate_assignments():
    """Remove duplicate numbers from assigned database"""
    assigned_numbers = read_assigned_numbers()
    unassigned_numbers = read_unassigned_numbers()
    
    # Track seen numbers
    seen_numbers = set()
    clean_assigned = []
    duplicates_found = []
    moved_to_unassigned = []
    
    for item in assigned_numbers:
        number = item['Number']
        
        if number in seen_numbers:
            # This is a duplicate
            duplicates_found.append(item)
            
            # Check if number exists in unassigned (it shouldn't)
            in_unassigned = any(u['Number'] == number for u in unassigned_numbers)
            if not in_unassigned:
                # Add to unassigned pool
                unassigned_numbers.append({
                    'Project': item['Project'],
                    'Number': number,
                    'DateAdded': datetime.now().strftime('%Y-%m-%d')
                })
                moved_to_unassigned.append({
                    'number': number,
                    'original_client': item['Client'],
                    'project': item['Project']
                })
        else:
            seen_numbers.add(number)
            clean_assigned.append(item)
    
    # Update databases
    write_assigned_numbers(clean_assigned)
    write_unassigned_numbers(unassigned_numbers)
    
    return {
        'total_before': len(assigned_numbers),
        'total_after': len(clean_assigned),
        'duplicates_removed': len(duplicates_found),
        'moved_to_unassigned': moved_to_unassigned,
        'duplicates': duplicates_found
    }

def get_duplicate_assignments():
    """Find all duplicate number assignments"""
    assigned_numbers = read_assigned_numbers()
    
    # Count occurrences of each number
    number_counts = defaultdict(list)
    for item in assigned_numbers:
        number_counts[item['Number']].append(item)
    
    # Find duplicates (numbers assigned to multiple clients)
    duplicates = {}
    for number, items in number_counts.items():
        if len(items) > 1:
            duplicates[number] = items
    return duplicates

def get_duplicate_report():
    """Get a detailed report of duplicate assignments"""
    duplicates = get_duplicate_assignments()
    
    # Format for response
    report = []
    for number, items in duplicates.items():
        clients = [item['Client'] for item in items]
        projects = list(set([item['Project'] for item in items]))
        dates = [item['DateAdded'] for item in items]
        
        report.append({
            'number': number,
            'count': len(items),
            'clients': clients,
            'projects': projects,
            'dates': dates,
            'items': items
        })
    
    return {
        'total_duplicate_numbers': len(duplicates),
        'total_duplicate_assignments': sum(len(items) for items in duplicates.values()),
        'report': report
    }

def cleanup_specific_duplicates(number_list):
    """Clean up specific duplicate numbers"""
    assigned_numbers = read_assigned_numbers()
    unassigned_numbers = read_unassigned_numbers()
    
    cleaned_count = 0
    cleaned_details = []
    
    for target_number in number_list:
        # Find all occurrences of this number
        occurrences = [item for item in assigned_numbers if item['Number'] == target_number]
        
        if len(occurrences) > 1:
            # Keep the first occurrence (earliest date)
            occurrences.sort(key=lambda x: x.get('DateAdded', ''))
            to_keep = occurrences[0]
            to_remove = occurrences[1:]
            
            # Remove duplicates from assigned
            assigned_numbers = [item for item in assigned_numbers if item not in to_remove]
            
            # Add removed numbers to unassigned (if not already there)
            for item in to_remove:
                if not any(u['Number'] == target_number for u in unassigned_numbers):
                    unassigned_numbers.append({
                        'Project': item['Project'],
                        'Number': target_number,
                        'DateAdded': datetime.now().strftime('%Y-%m-%d')
                    })
                
                cleaned_details.append({
                    'number': target_number,
                    'kept_with': to_keep['Client'],
                    'removed_from': item['Client'],
                    'project': item['Project']
                })
            
            cleaned_count += len(to_remove)
    
    # Update databases
    if cleaned_count > 0:
        write_assigned_numbers(assigned_numbers)
        write_unassigned_numbers(unassigned_numbers)
    
    return {
        'cleaned_count': cleaned_count,
        'details': cleaned_details
    }

def fix_client_duplicates(client1, client2):
    """Fix duplicates between two specific clients"""
    assigned_numbers = read_assigned_numbers()
    
    # Get numbers for both clients
    client1_numbers = {item['Number'] for item in assigned_numbers if item['Client'] == client1}
    client2_numbers = {item['Number'] for item in assigned_numbers if item['Client'] == client2}
    
    # Find common numbers
    common_numbers = client1_numbers.intersection(client2_numbers)
    
    if not common_numbers:
        return {
            'success': False,
            'message': f'No common numbers found between {client1} and {client2}'
        }
    
    # Clean up these specific duplicates
    result = cleanup_specific_duplicates(list(common_numbers))
    
    return {
        'success': True,
        'message': f'Removed {result["cleaned_count"]} duplicate numbers between {client1} and {client2}',
        'details': result
    }

# ===== END DUPLICATE CLEANUP FUNCTIONS =====

# Migration function to convert existing JSON files to CSV
def migrate_json_to_csv():
    """Migrate existing JSON files to CSV format (one-time use)"""
    json_unassigned = os.path.join(DATA_FOLDER, 'unassigned_numbers.json')
    json_assigned = os.path.join(DATA_FOLDER, 'assigned_numbers.json')
    json_clients = os.path.join(DATA_FOLDER, 'clients.json')
    
    # Migrate unassigned numbers
    if os.path.exists(json_unassigned) and not os.path.exists(UNASSIGNED_FILE):
        try:
            with open(json_unassigned, 'r', encoding='utf-8') as f:
                data = json.load(f)
            write_unassigned_numbers(data)
            print(f"Migrated {len(data)} unassigned numbers to CSV")
        except Exception as e:
            print(f"Error migrating unassigned numbers: {e}")
    
    # Migrate assigned numbers
    if os.path.exists(json_assigned) and not os.path.exists(ASSIGNED_FILE):
        try:
            with open(json_assigned, 'r', encoding='utf-8') as f:
                data = json.load(f)
            write_assigned_numbers(data)
            print(f"Migrated {len(data)} assigned numbers to CSV")
        except Exception as e:
            print(f"Error migrating assigned numbers: {e}")
    
    # Migrate clients - handle both old and new formats
    if os.path.exists(json_clients) and not os.path.exists(CLIENTS_FILE):
        try:
            with open(json_clients, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Convert to new format
            clients_data = []
            for item in data:
                if 'name' in item:  # Old format
                    clients_data.append({
                        'Client': item['name'],
                        'DateCreated': datetime.now().strftime('%Y-%m-%d')
                    })
                elif 'Client' in item:  # Already new format
                    clients_data.append(item)
            
            write_clients(clients_data)
            print(f"Migrated {len(clients_data)} clients to CSV")
        except Exception as e:
            print(f"Error migrating clients: {e}")

# NEW: Function to migrate existing clients.csv to new format
def migrate_clients_to_new_format():
    """Migrate existing clients.csv from old format to new format"""
    try:
        if os.path.exists(CLIENTS_FILE):
            with open(CLIENTS_FILE, 'r', encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                
                # Check if we need migration
                if rows and 'name' in rows[0]:
                    print("Migrating clients.csv from old format to new format...")
                    clients_data = []
                    for row in rows:
                        if 'name' in row and row['name'].strip():
                            clients_data.append({
                                'Client': row['name'].strip(),
                                'DateCreated': datetime.now().strftime('%Y-%m-%d')
                            })
                    
                    write_clients(clients_data)
                    print(f"Migrated {len(clients_data)} clients to new format")
                    return True
    except Exception as e:
        print(f"Error during clients migration: {e}")
    
    return False

# Run migration on import if needed
migrate_json_to_csv()
migrate_clients_to_new_format()  # Run clients migration too
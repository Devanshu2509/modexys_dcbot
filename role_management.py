"""
Simple Role Management System for Discord Bot HR Portal
Supports basic software company roles with simple authentication
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

# Discord Role IDs from .env file
ADMIN_ROLE_ID = os.getenv('ADMIN_ROLE_ID')
HR_ROLE_ID = os.getenv('HR_ROLE_ID') 
MANAGER_ROLE_ID = os.getenv('MANAGER_ROLE_ID')
EMPLOYEE_ROLE_ID = os.getenv('EMPLOYEE_ROLE_ID')

# Additional Discord Role IDs for new roles
DEVELOPER_ROLE_ID = os.getenv('DEVELOPER_ROLE_ID')
DESIGNER_ROLE_ID = os.getenv('DESIGNER_ROLE_ID')
TESTER_ROLE_ID = os.getenv('TESTER_ROLE_ID')
CONTENT_WRITER_ROLE_ID = os.getenv('CONTENT_WRITER_ROLE_ID')

# Discord Server ID and Bot Token
DISCORD_GUILD_ID = "1379870946734641212"  # Your actual server ID
DISCORD_BOT_TOKEN = os.getenv('DISCORD_TOKEN')

# Fallback: Admin Discord IDs
FALLBACK_ADMIN_DISCORD_IDS = [
    "1293459975443709964",  # Your Discord ID (Devanshu Sharma)
    "1379862192534327377",  # Bot owner ID
]

# Email domain-based role assignment (fallback)
ADMIN_EMAIL_DOMAINS = [
    "@yourcompany.com",
]

HR_EMAIL_DOMAINS = [
    "@hr.yourcompany.com",
]

# Simple Role System - Available roles in the system
AVAILABLE_ROLES = {
    'admin': {
        'display_name': 'Administrator',
        'level': 10,
        'permissions': ['all'],
        'description': 'System administrators with full access'
    },
    'management': {
        'display_name': 'Management',
        'level': 8,
        'permissions': ['manage_employees', 'manage_projects', 'assign_tasks', 'view_reports', 'manage_leaves'],
        'description': 'Management team with operational access'
    },
    'hr': {
        'display_name': 'Human Resources',
        'level': 7,
        'permissions': ['manage_employees', 'manage_payroll', 'manage_leaves', 'view_reports', 'manage_attendance'],
        'description': 'HR team for employee management'
    },
    'receptionist': {
        'display_name': 'Receptionist',
        'level': 6,
        'permissions': ['manage_visitors', 'manage_meetings', 'view_reports'],
        'description': 'Front desk and visitor management'
    },
    'developer': {
        'display_name': 'Developer',
        'level': 5,
        'permissions': ['view_projects', 'manage_tasks', 'view_bug_reports', 'manage_bug_reports'],
        'description': 'Software developers and programmers'
    },
    'designer': {
        'display_name': 'Designer',
        'level': 5,
        'permissions': ['view_projects', 'manage_tasks'],
        'description': 'UI/UX and graphic designers'
    },
    'tester': {
        'display_name': 'Tester',
        'level': 5,
        'permissions': ['view_projects', 'create_bug_reports', 'manage_bug_reports'],
        'description': 'QA testers and quality assurance'
    },
    'content_writer': {
        'display_name': 'Content Writer',
        'level': 4,
        'permissions': ['view_projects', 'manage_tasks'],
        'description': 'Content creators and technical writers'
    },
    'employee': {
        'display_name': 'Employee',
        'level': 2,
        'permissions': ['basic_access'],
        'description': 'General employee with basic access'
    }
}

# Discord Role to System Role Mapping
DISCORD_ROLE_MAPPING = {
    ADMIN_ROLE_ID: 'admin',
    MANAGER_ROLE_ID: 'management',
    HR_ROLE_ID: 'hr',
    DEVELOPER_ROLE_ID: 'developer',
    DESIGNER_ROLE_ID: 'designer',
    TESTER_ROLE_ID: 'tester',
    CONTENT_WRITER_ROLE_ID: 'content_writer',
    EMPLOYEE_ROLE_ID: 'employee',
}

def get_user_discord_roles(discord_id):
    """Get user's Discord roles from the Discord API"""
    if not DISCORD_GUILD_ID or not DISCORD_BOT_TOKEN:
        print("Discord Guild ID or Bot Token not configured")
        return []
    
    try:
        headers = {
            'Authorization': f'Bot {DISCORD_BOT_TOKEN}',
            'Content-Type': 'application/json'
        }
        
        url = f'https://discord.com/api/v10/guilds/{DISCORD_GUILD_ID}/members/{discord_id}'
        response = requests.get(url, headers=headers)
        
        if response.status_code == 200:
            member_data = response.json()
            return member_data.get('roles', [])
        else:
            print(f"Failed to fetch Discord roles: {response.status_code}")
            return []
            
    except Exception as e:
        print(f"Error fetching Discord roles: {e}")
        return []

def get_user_role_from_discord_roles(discord_id):
    """Determine user role based on Discord server roles with priority system"""
    user_roles = get_user_discord_roles(discord_id)
    print(f"User {discord_id} has Discord roles: {user_roles}")
    
    # Check fallback admin IDs first
    if str(discord_id) in FALLBACK_ADMIN_DISCORD_IDS:
        return 'admin'
    
    # Find highest priority role
    matched_roles = []
    for role_id in user_roles:
        if role_id in DISCORD_ROLE_MAPPING:
            system_role = DISCORD_ROLE_MAPPING[role_id]
            matched_roles.append(system_role)
    
    if not matched_roles:
        return 'employee'  # Default role
    
    # Sort by role level (highest first)
    matched_roles.sort(key=lambda role: get_role_level(role), reverse=True)
    return matched_roles[0]

def get_user_role_from_email(email):
    """Determine user role based on email domain"""
    if not email:
        return 'employee'
    
    for domain in ADMIN_EMAIL_DOMAINS:
        if email.endswith(domain):
            return 'admin'
    
    for domain in HR_EMAIL_DOMAINS:
        if email.endswith(domain):
            return 'hr'
    
    return 'employee'

def determine_user_role(discord_id, email=None):
    """Determine the most appropriate role for a user"""
    # First check Discord server roles
    role_from_discord = get_user_role_from_discord_roles(discord_id)
    if role_from_discord != 'employee':
        return role_from_discord
    
    # Then check email domain
    if email:
        role_from_email = get_user_role_from_email(email)
        if role_from_email != 'employee':
            return role_from_email
    
    return 'employee'

# Role information functions
def get_role_info(role_name):
    """Get detailed information about a role"""
    return AVAILABLE_ROLES.get(role_name, {
        'display_name': role_name.replace('_', ' ').title(),
        'level': 1,
        'permissions': ['basic_access'],
        'description': 'Unknown role'
    })

def get_role_display_name(role_name):
    """Get the display name for a role"""
    role_info = get_role_info(role_name)
    return role_info['display_name']

def get_role_level(role_name):
    """Get the hierarchy level for a role"""
    role_info = get_role_info(role_name)
    return role_info['level']

def get_role_permissions(role_name):
    """Get permissions for a role"""
    role_info = get_role_info(role_name)
    return role_info['permissions']

def has_permission(user_role, permission):
    """Check if a role has a specific permission"""
    permissions = get_role_permissions(user_role)
    
    # Admin has all permissions
    if 'all' in permissions:
        return True
    
    return permission in permissions

def can_manage_role(manager_role, target_role):
    """Check if a manager role can manage a target role"""
    manager_level = get_role_level(manager_role)
    target_level = get_role_level(target_role)
    
    # Can only manage roles at lower levels
    return manager_level > target_level

def get_all_roles():
    """Get all available roles"""
    return AVAILABLE_ROLES

# Simple permission checking functions
def can_access_admin_panel(user_role):
    """Check if user can access admin panel"""
    return user_role == 'admin'

def can_access_hr_features(user_role):
    """Check if user can access HR features"""
    return user_role in ['admin', 'hr']

def can_access_management_features(user_role):
    """Check if user can access management features"""
    return user_role in ['admin', 'management', 'hr']

def can_modify_user_roles(user_role):
    """Check if user can modify other user roles"""
    return user_role in ['admin', 'hr']

def can_manage_projects(user_role):
    """Check if user can manage projects"""
    return user_role in ['admin', 'management']

def can_manage_bug_reports(user_role):
    """Check if user can manage bug reports"""
    return user_role in ['admin', 'management', 'developer', 'tester']

def can_create_bug_reports(user_role):
    """Check if user can create bug reports"""
    return user_role in ['admin', 'hr', 'management', 'developer', 'designer', 'tester', 'content_writer']

def can_assign_tasks(user_role):
    """Check if user can assign tasks"""
    return user_role in ['admin', 'management']

def can_view_reports(user_role):
    """Check if user can view reports"""
    return user_role in ['admin', 'management', 'hr']

def get_available_roles_for_assignment(assigner_role):
    """Get list of roles that the assigner can assign to others"""
    assigner_level = get_role_level(assigner_role)
    
    available_roles = []
    for role_name, role_info in AVAILABLE_ROLES.items():
        if role_info['level'] < assigner_level:
            available_roles.append(role_name)
    
    return available_roles

def validate_role_assignment(assigner_role, target_role):
    """Validate if an assigner can assign a specific role"""
    if assigner_role == 'admin':
        return True  # Admin can assign any role
    
    if assigner_role == 'hr':
        # HR can assign employee, developer, designer, tester, content_writer
        return target_role in ['employee', 'developer', 'designer', 'tester', 'content_writer']
    
    if assigner_role == 'management':
        # Management can assign employee roles only
        return target_role in ['employee', 'developer', 'designer', 'tester', 'content_writer']
    
    return False  # Other roles cannot assign roles

def get_management_roles():
    """Get roles that have management privileges"""
    return ['admin', 'management', 'hr']

def get_technical_roles():
    """Get technical roles"""
    return ['developer', 'designer', 'tester', 'content_writer'] 
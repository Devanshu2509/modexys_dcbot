"""
Role Management System for Discord Bot HR Portal
Uses Discord server roles to determine web app permissions
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

# Discord Role IDs from .env file (using your actual variable names)
ADMIN_ROLE_ID = os.getenv('ADMIN_ROLE_ID')
HR_ROLE_ID = os.getenv('HR_ROLE_ID') 
MANAGER_ROLE_ID = os.getenv('MANAGER_ROLE_ID')
EMPLOYEE_ROLE_ID = os.getenv('EMPLOYEE_ROLE_ID')

# Discord Server ID and Bot Token (for API calls)
# Note: APPLICATION_ID is the bot's application ID, we need the actual Guild/Server ID
DISCORD_GUILD_ID = "1379870946734641212"  # Your actual server ID (TEst Server)
DISCORD_BOT_TOKEN = os.getenv('DISCORD_TOKEN')  # Using your DISCORD_TOKEN

# Fallback: Admin Discord IDs - these users get admin access if role check fails
FALLBACK_ADMIN_DISCORD_IDS = [
    "1293459975443709964",  # Your Discord ID (Devanshu Sharma)
    "1379862192534327377",  # Bot owner ID
]

# Email domain-based role assignment (fallback)
ADMIN_EMAIL_DOMAINS = [
    "@yourcompany.com",  # Admins from company domain
]

HR_EMAIL_DOMAINS = [
    "@hr.yourcompany.com",  # HR from HR domain
]

def get_user_discord_roles(discord_id):
    """
    Get user's Discord roles from the Discord API
    """
    if not DISCORD_GUILD_ID or not DISCORD_BOT_TOKEN:
        print("Discord Guild ID or Bot Token not configured")
        return []
    
    try:
        headers = {
            'Authorization': f'Bot {DISCORD_BOT_TOKEN}',
            'Content-Type': 'application/json'
        }
        
        # Get guild member info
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
    """
    Determine user role based on Discord server roles
    """
    # Get user's Discord roles
    user_roles = get_user_discord_roles(discord_id)
    print(f"User {discord_id} has Discord roles: {user_roles}")
    
    # Check for admin role (highest priority)
    if ADMIN_ROLE_ID and ADMIN_ROLE_ID in user_roles:
        return 'admin'
    
    # Check for HR role
    if HR_ROLE_ID and HR_ROLE_ID in user_roles:
        return 'hr'
    
    # Check for manager role
    if MANAGER_ROLE_ID and MANAGER_ROLE_ID in user_roles:
        return 'management'
    
    # Check for employee role
    if EMPLOYEE_ROLE_ID and EMPLOYEE_ROLE_ID in user_roles:
        return 'employee'
    
    # Fallback: Check hardcoded admin IDs
    if str(discord_id) in FALLBACK_ADMIN_DISCORD_IDS:
        return 'admin'
    
    return 'employee'  # Default role

def get_user_role_from_email(email):
    """
    Determine user role based on email domain
    """
    if not email:
        return 'employee'
    
    for domain in ADMIN_EMAIL_DOMAINS:
        if email.endswith(domain):
            return 'admin'
    
    for domain in HR_EMAIL_DOMAINS:
        if email.endswith(domain):
            return 'hr'
    
    return 'employee'  # Default role

def determine_user_role(discord_id, email=None):
    """
    Determine the most appropriate role for a user
    Priority: Discord server roles > email domain > fallback
    """
    # First check Discord server roles (highest priority)
    role_from_discord = get_user_role_from_discord_roles(discord_id)
    if role_from_discord != 'employee':
        return role_from_discord
    
    # Then check email domain (fallback)
    if email:
        role_from_email = get_user_role_from_email(email)
        if role_from_email != 'employee':
            return role_from_email
    
    return 'employee'  # Default

def can_access_admin_panel(user_role):
    """Check if user can access admin panel"""
    return user_role in ['admin']

def can_access_hr_features(user_role):
    """Check if user can access HR features"""
    return user_role in ['admin', 'hr']

def can_access_management_features(user_role):
    """Check if user can access management features"""
    return user_role in ['admin', 'hr', 'management']

def can_modify_user_roles(user_role):
    """Check if user can modify other user roles"""
    return user_role in ['admin'] 
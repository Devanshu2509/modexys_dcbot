"""
Simple Permission Manager for Route Access Control
Provides config-driven permission system without breaking existing functionality
"""
import json
import os
from functools import wraps
from flask import current_app, request, flash, redirect, url_for, jsonify
from flask_login import current_user

class PermissionManager:
    """Simple permission manager that loads config and checks permissions"""
    
    def __init__(self):
        self.config = None
        self.load_config()
    
    def load_config(self):
        """Load permissions config from JSON file"""
        try:
            config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config', 'route_permissions.json')
            with open(config_path, 'r') as f:
                self.config = json.load(f)
        except Exception as e:
            print(f"Warning: Could not load permissions config: {e}")
            # Fallback to empty config
            self.config = {"route_permissions": {}, "permission_groups": {}}
    
    def get_allowed_roles(self, route_name):
        """Get allowed roles for a route"""
        if not self.config:
            return None  # Fall back to existing system
        
        # Check direct route permission
        route_permissions = self.config.get("route_permissions", {})
        allowed_roles = route_permissions.get(route_name)
        
        # If route uses permission group, expand it
        if isinstance(allowed_roles, str) and allowed_roles.startswith("@"):
            group_name = allowed_roles[1:]  # Remove @ prefix
            permission_groups = self.config.get("permission_groups", {})
            allowed_roles = permission_groups.get(group_name, [])
        
        return allowed_roles
    
    def check_permission(self, route_name, user_role=None):
        """Check if user has permission for a route"""
        if not user_role:
            if not current_user.is_authenticated:
                return False
            user_role = current_user.role
        
        allowed_roles = self.get_allowed_roles(route_name)
        
        # If no config found, allow access (fallback to existing system)
        if allowed_roles is None:
            return True
        
        return user_role in allowed_roles
    
    def has_any_permission(self, route_names, user_role=None):
        """Check if user has permission for any of the given routes"""
        if not user_role:
            if not current_user.is_authenticated:
                return False
            user_role = current_user.role
        
        for route_name in route_names:
            if self.check_permission(route_name, user_role):
                return True
        return False

# Global permission manager instance
permission_manager = PermissionManager()

def require_permission(route_name, api_response=False):
    """
    Decorator to check route permissions based on config
    
    Args:
        route_name (str): Name of the route in config (e.g., 'employees.add')
        api_response (bool): If True, return JSON response for API endpoints
    
    Usage:
        @require_permission('employees.add')
        def add_employee():
            # Your route logic here
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                if api_response:
                    return jsonify({'error': 'Authentication required'}), 401
                return redirect(url_for('login'))
            
            # Check permission
            if not permission_manager.check_permission(route_name, current_user.role):
                if api_response:
                    return jsonify({'error': 'Permission denied'}), 403
                
                flash('You do not have permission to access this page.', 'error')
                return redirect(url_for('dashboard'))
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator

def check_permission(route_name, user_role=None):
    """Helper function to check permissions in templates or code"""
    return permission_manager.check_permission(route_name, user_role)

def get_user_accessible_routes(user_role=None):
    """Get all routes accessible to a user role"""
    if not user_role:
        if not current_user.is_authenticated:
            return []
        user_role = current_user.role
    
    accessible_routes = []
    if permission_manager.config:
        route_permissions = permission_manager.config.get("route_permissions", {})
        for route_name, allowed_roles in route_permissions.items():
            if user_role in allowed_roles:
                accessible_routes.append(route_name)
    
    return accessible_routes

def reload_permissions():
    """Reload permissions config (useful for development)"""
    permission_manager.load_config()
    return True

# Backwards compatibility functions (keep existing role functions working)
def can_access_hr_features(user_role):
    """Backwards compatible function for HR features"""
    return permission_manager.check_permission('employees', user_role)

def can_manage_projects(user_role):
    """Backwards compatible function for project management"""
    return permission_manager.check_permission('projects.edit', user_role)

def can_access_admin_panel(user_role):
    """Backwards compatible function for admin panel"""
    return permission_manager.check_permission('admin_panel', user_role)

def can_manage_bug_reports(user_role):
    """Backwards compatible function for bug management"""
    return permission_manager.check_permission('bugs.manage', user_role)

def can_assign_tasks(user_role):
    """Backwards compatible function for task assignment"""
    return permission_manager.check_permission('tasks.assign', user_role)

def can_view_reports(user_role):
    """Backwards compatible function for viewing reports"""
    return user_role in ['admin', 'hr', 'management'] 
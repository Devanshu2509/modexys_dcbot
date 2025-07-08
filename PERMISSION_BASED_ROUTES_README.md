# Permission-Based Routes System

## 📋 Overview

This Discord Bot HR Portal uses a comprehensive role-based access control (RBAC) system to manage user permissions across web routes, Discord bot commands, and API endpoints. This document provides a complete guide on how the system works and where to make changes.

## 🎭 Current Role Structure

### Available Roles (in order of hierarchy):
1. **Admin** - Full system access
2. **Management** - Project management and technical role assignment
3. **HR** - Human resources and employee management
4. **Developer** - Bug management and development features
5. **Designer** - Design-related features and bug reporting
6. **Tester** - Testing and bug reporting features
7. **Content Writer** - Content creation and bug reporting
8. **Employee** - Basic employee features

## 🗺️ System Architecture

### Two-Layer Permission System:

1. **Centralized Role Management** (`role_management.py`)
   - Role definitions and hierarchies
   - Permission functions
   - Feature access control

2. **Route-Level Access Control** (`web_app.py`)
   - Individual route protection
   - Real-time permission checks
   - User interface restrictions

---

## 📍 Where to Make Changes

### 🎯 **OPTION 1: Centralized Approach (RECOMMENDED)**

#### File: `role_management.py`
**Lines: 15-88** - Role Definitions
```python
SOFTWARE_COMPANY_ROLES = {
    'admin': {
        'display_name': 'Admin',
        'level': 10,
        'permissions': ['all'],
        'description': 'Full system administrator'
    },
    # Add new roles here
}
```

**Lines: 90-301** - Permission Functions
```python
def can_access_hr_features(role):
    """Check if user can access HR features"""
    return role in ['admin', 'hr']

def can_manage_projects(role):
    """Check if user can manage projects"""
    return role in ['admin', 'management']

# Add new permission functions here
```

#### How to Add New Permissions:
1. **Add a new permission function** in `role_management.py`:
```python
def can_access_new_feature(role):
    """Check if user can access new feature"""
    return role in ['admin', 'hr', 'management']
```

2. **Import and use in routes** in `web_app.py`:
```python
from role_management import can_access_new_feature

@app.route('/new-feature')
@login_required
def new_feature():
    if not can_access_new_feature(current_user.role):
        flash('You do not have permission to access this feature.', 'error')
        return redirect(url_for('dashboard'))
    # Your route logic here
```

### 🎯 **OPTION 2: Direct Route Modification**

#### File: `web_app.py`
**Key locations with role checks:**

| Line Range | Feature | Current Check |
|------------|---------|---------------|
| 487 | Add Employee | `['admin', 'hr']` |
| 819 | Edit Employee | `['admin', 'hr']` |
| 1078 | View Employee | `['admin', 'hr', 'management']` |
| 1345 | Add Task | `['admin', 'hr', 'management']` |
| 3010 | Manage Projects | `['admin', 'management']` |
| 4345 | Social Activities | `['admin', 'hr']` |
| 5614+ | Bug Reports | Various role combinations |

#### Quick Search Commands:
```bash
# Find all permission checks
grep -n "current_user.role" web_app.py

# Find specific feature checks
grep -n "not in \[" web_app.py

# Find admin-only features
grep -n "admin.*hr.*management" web_app.py
```

---

## 🔧 Common Modification Scenarios

### **Scenario 1: Add a new role**

1. **Update `role_management.py` lines 15-88:**
```python
SOFTWARE_COMPANY_ROLES = {
    # ... existing roles ...
    'new_role': {
        'display_name': 'New Role',
        'level': 5,
        'permissions': ['feature1', 'feature2'],
        'description': 'Description of new role'
    }
}
```

2. **Update permission functions (lines 90-301):**
```python
def can_access_feature(role):
    return role in ['admin', 'hr', 'new_role']
```

3. **Update templates:**
   - `templates/add_employee.html` (lines 50-58)
   - `templates/edit_employee.html` (lines 88-105)
   - `templates/employees.html` (role badges)

### **Scenario 2: Change existing permissions**

**Example: Allow Developers to manage projects**

**Method 1 (Recommended):** Update `role_management.py`
```python
def can_manage_projects(role):
    return role in ['admin', 'management', 'developer']  # Added developer
```

**Method 2:** Direct update in `web_app.py` line 3010
```python
if current_user.role not in ['admin', 'management', 'developer']:
```

### **Scenario 3: Add a completely new feature**

1. **Create permission function in `role_management.py`:**
```python
def can_access_inventory(role):
    """Check if user can access inventory management"""
    return role in ['admin', 'management']
```

2. **Create route in `web_app.py`:**
```python
@app.route('/inventory')
@login_required
def inventory():
    if not can_access_inventory(current_user.role):
        flash('You do not have permission to access inventory.', 'error')
        return redirect(url_for('dashboard'))
    
    # Your inventory logic here
    return render_template('inventory.html')
```

3. **Add to navigation templates** (if needed)

---

## 📊 Current Permission Matrix

| Feature | Admin | Management | HR | Developer | Designer | Tester | Content Writer | Employee |
|---------|-------|------------|----|-----------|------------|--------|---------------|----------|
| **Employee Management** | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Project Management** | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Task Assignment** | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Payroll & Salary** | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Bug Management** | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Bug Reporting** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ |
| **Rewards System** | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Recruitment** | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ |
| **Audit Logs** | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ |

---

## 🛠️ Step-by-Step Guide for Adding New Routes

### **Step 1: Plan Your Permission Structure**
- Decide which roles should have access
- Consider security implications
- Plan for future scalability

### **Step 2: Add Permission Function**
**File:** `role_management.py` (lines 90-301)
```python
def can_access_your_feature(role):
    """Check if user can access your feature"""
    return role in ['admin', 'hr']  # Customize roles as needed
```

### **Step 3: Create the Route**
**File:** `web_app.py`
```python
@app.route('/your-feature')
@login_required
def your_feature():
    if not can_access_your_feature(current_user.role):
        flash('You do not have permission to access this feature.', 'error')
        return redirect(url_for('dashboard'))
    
    # Your feature logic here
    return render_template('your_feature.html')
```

### **Step 4: Add to Navigation (Optional)**
**Files:** `templates/base.html` or relevant template files

### **Step 5: Test Thoroughly**
- Test with each role type
- Verify redirects work correctly
- Check error messages display properly

---

## 🚨 Security Best Practices

### **1. Always Use Server-Side Checks**
```python
# ✅ GOOD - Server-side check
@app.route('/admin-panel')
@login_required
def admin_panel():
    if current_user.role != 'admin':
        flash('Access denied.', 'error')
        return redirect(url_for('dashboard'))

# ❌ BAD - Only client-side check
# Never rely only on template conditional rendering
```

### **2. Use Consistent Permission Functions**
```python
# ✅ GOOD - Centralized function
if not can_access_hr_features(current_user.role):

# ❌ BAD - Hardcoded everywhere
if current_user.role not in ['admin', 'hr']:
```

### **3. Follow Principle of Least Privilege**
- Start with restrictive permissions
- Grant access only as needed
- Regularly review permissions

### **4. Handle Edge Cases**
```python
# Handle users without roles
if not current_user.role:
    flash('Your account needs role assignment.', 'warning')
    return redirect(url_for('profile'))

# Handle inactive users
if not current_user.is_active:
    flash('Your account is inactive.', 'error')
    return redirect(url_for('logout'))
```

---

## 🔍 Troubleshooting

### **Common Issues:**

1. **Users can't access features they should**
   - Check role assignment in database
   - Verify permission function logic
   - Check for typos in role names

2. **Permission changes not taking effect**
   - Restart the web application
   - Clear browser cache
   - Check if user needs to log out/in

3. **Inconsistent permissions**
   - Use centralized functions instead of hardcoded lists
   - Search for all occurrences: `grep -r "role.*in.*\[" .`

### **Debugging Commands:**
```bash
# Find all permission checks
grep -rn "current_user.role" web_app.py

# Find hardcoded role lists
grep -rn "\['admin'" web_app.py

# Check for inconsistencies
grep -rn "not in \[" web_app.py
```

---

## 📚 Related Files

| File | Purpose | Key Lines |
|------|---------|-----------|
| `role_management.py` | Role definitions & permissions | 15-88, 90-301 |
| `web_app.py` | Route protection & access control | Search "current_user.role" |
| `models/database.py` | User model & role storage | User class |
| `templates/edit_employee.html` | Role selection dropdowns | 88-105 |
| `templates/add_employee.html` | Role selection for new users | 50-58 |
| `templates/employees.html` | Role display & management | Role badges section |

---

## 📞 Quick Reference

### **Adding a New Permission:**
1. Add function to `role_management.py`
2. Import and use in `web_app.py`
3. Test with different roles

### **Modifying Existing Permission:**
1. Update the role list in permission function
2. Or directly in `web_app.py` route

### **Emergency Access Lockout:**
1. Use `setup_admin.py` to create admin user
2. Or directly modify database user role

---

## 🎯 Best Practices Summary

1. **Use centralized permission functions** in `role_management.py`
2. **Always check permissions server-side** in routes
3. **Follow consistent naming conventions** for roles
4. **Document any custom permissions** you add
5. **Test thoroughly** with all role types
6. **Keep security in mind** - principle of least privilege
7. **Use meaningful error messages** for better UX

---

*Last Updated: July 1, 2025*
*For questions or clarifications, refer to the codebase or contact the development team.* 
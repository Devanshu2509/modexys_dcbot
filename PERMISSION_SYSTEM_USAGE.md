# 🔐 Simple Config-Based Permission System

## ✅ **What This Solves**

**Before:** Manual permission checks scattered everywhere
```python
if current_user.role not in ['admin', 'hr']:
    flash('You do not have permission...', 'error')
    return redirect(url_for('dashboard'))
```

**After:** Clean config-driven approach
```python
@require_permission('employees.add')
def add_employee():
    # No manual checks needed!
```

## 🚀 **How to Use**

### **Step 1: Convert a Route**

1. **Add the import:**
```python
from utils.permission_manager import require_permission
```

2. **Add the decorator:**
```python
@app.route('/employees/add', methods=['GET', 'POST'])
@login_required
@require_permission('employees.add')  # ← Add this line
def add_employee():
    # Remove manual permission check!
    # if current_user.role not in ['admin', 'hr']:  ← Delete this
    #     flash('You do not have permission...', 'error')
    #     return redirect(url_for('dashboard'))
    
    # Your route logic here...
```

3. **For API routes:**
```python
@app.route('/api/employees/<int:id>', methods=['DELETE'])
@login_required
@require_permission('employees.delete', api_response=True)  # ← API support
def delete_employee(id):
    # Returns JSON errors automatically
```

### **Step 2: Manage Permissions**

**Just edit `config/route_permissions.json`:**

```json
{
  "route_permissions": {
    "employees.add": ["admin", "hr"],
    "employees.edit": ["admin", "hr"],
    "tasks.add": ["admin", "hr", "management"],
    "projects.edit": ["admin", "management"]
  }
}
```

**Want to give management access to employee management?**
```json
"employees.add": ["admin", "hr", "management"]
```

**No code changes needed!** Just restart the app.

## 📋 **Available Route Names**

Check `config/route_permissions.json` for all available routes:

- `employees` - View employees
- `employees.add` - Add employees  
- `employees.edit` - Edit employees
- `employees.delete` - Delete employees
- `tasks.add` - Add tasks
- `tasks.assign` - Assign tasks
- `projects.edit` - Edit projects
- `bugs.manage` - Manage bugs
- `audit_logs` - View audit logs
- And many more...

## 🔄 **Backwards Compatibility**

✅ **Nothing breaks!** Your existing system still works:
- All Discord bot functions unchanged
- All role determination logic intact
- Gradual migration - convert routes one by one
- Both systems work together

## 🎯 **Quick Migration Guide**

### **Easy Routes (Start Here)**
```python
# 1. Simple page routes
@require_permission('employees')
def employees():

# 2. Add/Edit routes  
@require_permission('employees.add')
def add_employee():

# 3. API endpoints
@require_permission('employees.delete', api_response=True)
def delete_employee():
```

### **Complex Routes (Later)**
- Routes with multiple permission checks
- Routes with custom logic
- Routes with role hierarchy checks

## 🛠️ **Template Usage**

**Old way:**
```html
{% if current_user.role in ['admin', 'hr'] %}
    <a href="/employees/add">Add Employee</a>
{% endif %}
```

**New way:**
```html
<!-- First, make the function available in templates -->
<!-- Add this to web_app.py: -->
from utils.permission_manager import check_permission
app.jinja_env.globals.update(check_permission=check_permission)

<!-- Then use in templates: -->
{% if check_permission('employees.add') %}
    <a href="/employees/add">Add Employee</a>
{% endif %}
```

## 📊 **Permission Groups (Advanced)**

Instead of listing roles everywhere, use groups:

```json
{
  "permission_groups": {
    "hr_team": ["admin", "hr"],
    "management_team": ["admin", "hr", "management"],
    "technical_team": ["admin", "developer", "designer", "tester"]
  },
  
  "route_permissions": {
    "employees.add": "@hr_team",
    "projects.edit": "@management_team",
    "bugs.manage": "@technical_team"
  }
}
```

## 🔧 **Development Tips**

### **Test Permission Changes**
```python
# Reload config without restarting
from utils.permission_manager import reload_permissions
reload_permissions()
```

### **Debug Permissions**
```python
from utils.permission_manager import get_user_accessible_routes
accessible = get_user_accessible_routes('developer')
print(accessible)  # Shows all routes developer can access
```

### **Check Template Permissions**
```python
from utils.permission_manager import check_permission
can_edit = check_permission('employees.edit', 'hr')
print(can_edit)  # True/False
```

## 🚀 **Migration Strategy**

1. **Phase 1:** Convert simple routes (employees, tasks)
2. **Phase 2:** Convert API endpoints  
3. **Phase 3:** Convert complex routes
4. **Phase 4:** Update templates
5. **Phase 5:** Remove old manual checks

**No rush!** Both systems work together.

## ⚠️ **Important Notes**

- **Discord bot integration remains unchanged**
- **Existing role functions still work**
- **No breaking changes to current functionality**
- **Config changes require app restart**
- **Always test permission changes thoroughly**

## 🎉 **Benefits**

✅ **Centralized permissions** - One place to manage all access  
✅ **No code changes** for permission updates  
✅ **Consistent security** - No more missed permission checks  
✅ **Easy to audit** - All permissions visible in config  
✅ **Developer friendly** - Clean decorators  
✅ **Backwards compatible** - Nothing breaks

---

**Ready to try it?** Start with one simple route and see how much cleaner it is! 
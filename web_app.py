from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
from models.database import get_db_session, Task, LeaveRequest, Attendance, Project, UserPoints, Payroll, get_user_display_name, get_user_by_discord_id, User, EmployeeSalaryDetails, SalarySlip, SalarySlipTemplate, get_or_create_employee_salary_details, number_to_words
from role_management import determine_user_role, can_access_hr_features, can_access_admin_panel
from utils.timezone import get_ist_now, convert_to_ist, format_ist_time
from utils.discord_messaging import send_leave_status_notification
import json
import logging
# Discord OAuth imports
from authlib.integrations.flask_client import OAuth
import requests

load_dotenv()

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'your-secret-key-change-in-production')

# Discord OAuth Configuration
app.config['DISCORD_CLIENT_ID'] = os.getenv('DISCORD_CLIENT_ID')
app.config['DISCORD_CLIENT_SECRET'] = os.getenv('DISCORD_CLIENT_SECRET')
app.config['DISCORD_REDIRECT_URI'] = os.getenv('DISCORD_REDIRECT_URI', 'http://localhost:5000/auth/discord/callback')

oauth = OAuth(app)
discord = oauth.register(
    name='discord',
    client_id=app.config['DISCORD_CLIENT_ID'],
    client_secret=app.config['DISCORD_CLIENT_SECRET'],
    authorize_url='https://discord.com/api/oauth2/authorize',
    access_token_url='https://discord.com/api/oauth2/token',
    client_kwargs={
        'scope': 'identify email'
    }
)

# Flask-Login setup
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'info'

# Configure remember me duration (30 days)
app.permanent_session_lifetime = timedelta(days=30)
login_manager.remember_cookie_duration = timedelta(days=30)

# Make get_user_display_name available in templates
@app.template_global()
def get_user_display_name_template(user_id):
    """Template function to get user display name"""
    session = get_db_session()
    try:
        return get_user_display_name(session, user_id)
    finally:
        session.close()

@login_manager.user_loader
def load_user(user_id):
    session = get_db_session()
    try:
        return session.get(User, int(user_id))
    finally:
        session.close()

# Authentication routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'),
                               'favicon.ico', mimetype='image/vnd.microsoft.icon')

@app.route('/login')
def login():
    """Redirect to Discord OAuth"""
    try:
        # Capture the remember me preference
        remember_me = request.args.get('remember') == 'on'
        
        # Store remember preference in session for the OAuth callback
        session['remember_me'] = remember_me
        
        redirect_uri = url_for('auth_callback', _external=True)
        return discord.authorize_redirect(redirect_uri)
    except Exception as e:
        print(f"Discord OAuth redirect failed: {str(e)}")
        flash('Discord authentication is temporarily unavailable. Please try again later.', 'error')
        return render_template('login.html')

@app.route('/auth/discord/callback')
def auth_callback():
    """Handle Discord OAuth callback"""
    try:
        print("Starting Discord OAuth callback...")
        token = discord.authorize_access_token()
        print(f"Got token: {bool(token)}")
        
        # Get user info from Discord API
        headers = {'Authorization': f"Bearer {token['access_token']}"}
        resp = requests.get('https://discord.com/api/users/@me', headers=headers)
        user_info = resp.json()
        print(f"Got user info: {user_info}")
        
        discord_id = str(user_info['id'])
        discord_username = f"{user_info['username']}#{user_info.get('discriminator', '0000')}"
        display_name = user_info.get('global_name') or user_info['username']
        email = user_info.get('email')
        
        # Build Discord avatar URL
        avatar_url = None
        if user_info.get('avatar'):
            avatar_url = f"https://cdn.discordapp.com/avatars/{discord_id}/{user_info['avatar']}.png?size=256"
        else:
            # Use default Discord avatar if user doesn't have a custom one
            default_avatar_num = (int(discord_id) >> 22) % 6
            avatar_url = f"https://cdn.discordapp.com/embed/avatars/{default_avatar_num}.png"
        
        print(f"Parsed: discord_id={discord_id}, username={discord_username}, display_name={display_name}, avatar={avatar_url}")
        
        db_session = get_db_session()
        try:
            # First try to find user by discord_id
            user = db_session.query(User).filter_by(discord_id=discord_id).first()
            print(f"Found user by discord_id: {bool(user)}")
            
            if not user and email:
                # If not found by discord_id, try by email
                user = db_session.query(User).filter_by(email=email).first()
                print(f"Found user by email: {bool(user)}")
                
                if user:
                    # User exists with this email but no discord_id - link the accounts
                    # Update role based on Discord ID (in case they should get elevated permissions)
                    new_role = determine_user_role(discord_id, email)
                    if new_role != user.role and new_role in ['admin', 'hr', 'management']:
                        user.role = new_role
                        print(f"Updated role from '{user.role}' to '{new_role}' for linked account")
                    
                    user.discord_id = discord_id
                    user.discord_username = discord_username
                    user.name = display_name
                    user.avatar_url = avatar_url
                    db_session.commit()
                    print("Linked existing email user to Discord")
                    flash(f'Welcome back, {display_name}! Your Discord account has been linked.', 'success')
            
            if not user:
                # Determine user role based on Discord ID and email
                user_role = determine_user_role(discord_id, email)
                print(f"Assigned role '{user_role}' to new user")
                
                # Create new user
                user = User(
                    discord_id=discord_id,
                    discord_username=discord_username,
                    name=display_name,
                    real_name=display_name,  # Set both name fields initially
                    email=email,
                    password_hash='DISCORD_OAUTH_USER',  # Dummy value for OAuth users
                    role=user_role,  # Assigned role based on rules
                    avatar_url=avatar_url,  # Discord profile picture
                    is_active=True
                )
                db_session.add(user)
                db_session.commit()
                print("Created new user")
                flash(f'Welcome {display_name}! Your account has been created.', 'success')
            elif user.discord_id == discord_id:
                # Update existing Discord user info
                user.discord_username = discord_username
                user.name = display_name
                user.avatar_url = avatar_url  # Update avatar URL on each login
                if email and not user.email:
                    user.email = email
                db_session.commit()
                print("Updated existing Discord user")
                flash(f'Welcome back, {display_name}!', 'success')
            
            if user.is_active:
                print("User is active, logging in...")
                # Get remember me preference from Flask session
                remember_me = session.pop('remember_me', False)
                login_user(user, remember=remember_me)
                print(f"Login successful (remember={remember_me}), redirecting to dashboard")
                return redirect(url_for('dashboard'))
            else:
                print("User is not active")
                flash('Your account is disabled. Please contact an administrator.', 'error')
                return redirect(url_for('login'))
                
        except Exception as db_e:
            print(f"Database error: {str(db_e)}")
            db_session.rollback()
            raise db_e
        finally:
            db_session.close()
            
    except Exception as e:
        print(f"OAuth callback error: {str(e)}")
        import traceback
        traceback.print_exc()
        
        # Handle rate limiting specifically
        if "rate limited" in str(e).lower():
            flash('Discord authentication is temporarily rate limited. Please wait a few minutes and try again.', 'warning')
        else:
            flash(f'Authentication failed: {str(e)}', 'error')
        
        # Return to login page instead of redirecting to prevent loop
        return render_template('login.html')

@app.route('/auth/fallback', methods=['GET', 'POST'])
def fallback_login():
    """Fallback login for admins without Discord"""
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        remember_me = 'remember' in request.form
        
        db_session = get_db_session()
        try:
            user = db_session.query(User).filter_by(email=email).first()
            
            if user and user.password_hash and check_password_hash(user.password_hash, password) and user.is_active:
                login_user(user, remember=remember_me)
                flash(f'Logged in successfully!{"  You will be remembered for 30 days." if remember_me else ""}', 'success')
                next_page = request.args.get('next')
                return redirect(next_page) if next_page else redirect(url_for('dashboard'))
            else:
                flash('Invalid email or password', 'error')
        finally:
            db_session.close()
    
    return render_template('fallback_login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/settings')
@login_required
def settings():
    """User settings page"""
    return render_template('settings.html')

@app.route('/profile')
@login_required
def profile():
    """User profile page with real data from database"""
    session = get_db_session()
    try:
        # Removed unused imports: update_user_stats, get_recent_activities
        
        # Calculate simple statistics directly
        if current_user.discord_id:
            user_id = current_user.discord_id or str(current_user.id)
            # Calculate basic stats
            active_tasks = session.query(Task).filter_by(assigned_to=user_id, status='in_progress').count()
            completed_tasks = session.query(Task).filter_by(assigned_to=user_id, status='completed').count()
            pending_leaves = session.query(LeaveRequest).filter_by(user_id=user_id, status='pending').count()
            stats = {
                'active_tasks': active_tasks,
                'completed_tasks': completed_tasks,
                'pending_leaves': pending_leaves
            }
            activities = []  # Activity tracking removed
        else:
            stats = {'active_tasks': 0, 'completed_tasks': 0, 'pending_leaves': 0}
            activities = []
        
        return render_template('profile.html', user_stats=stats, recent_activities=activities)
    finally:
        session.close()

# Dashboard routes
@app.route('/dashboard')
@login_required
def dashboard():
    session = get_db_session()
    try:
        # Get dashboard statistics
        stats = {}
        
        if current_user.role in ['admin', 'hr', 'management']:
            stats['total_employees'] = session.query(User).filter_by(is_active=True).count()
            stats['pending_leaves'] = session.query(LeaveRequest).filter_by(status='pending').count()
            stats['active_tasks'] = session.query(Task).filter(Task.status.in_(['pending', 'in_progress'])).count()
            stats['total_projects'] = session.query(Project).count()
        
        # Get user-specific data
        user_tasks = []
        user_leaves = []
        
        if current_user.discord_id:
            user_tasks = session.query(Task).filter_by(assigned_to=current_user.discord_id).limit(5).all()
            user_leaves = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id).order_by(LeaveRequest.created_at.desc()).limit(5).all()
        
        return render_template('dashboard.html', stats=stats, user_tasks=user_tasks, user_leaves=user_leaves)
    finally:
        session.close()

# Employee Management (Unified with User Management)
@app.route('/employees')
@login_required
def employees():
    if not can_access_hr_features(current_user.role):
        flash('You do not have permission to access this page.', 'error')
        return redirect(url_for('dashboard'))
    
    session = get_db_session()
    try:
        # Get all users (both active and inactive for admin view)
        if current_user.role == 'admin':
            employees = session.query(User).all()  # Admin sees all users
        else:
            employees = session.query(User).filter_by(is_active=True).all()  # HR sees only active
        
        # Calculate statistics
        total_employees = len(employees)
        active_employees = len([emp for emp in employees if emp.is_active])
        inactive_employees = total_employees - active_employees
        
        # Role distribution
        role_stats = {}
        for emp in employees:
            role = emp.role or 'employee'
            role_stats[role] = role_stats.get(role, 0) + 1
        
        # Department distribution
        dept_stats = {}
        for emp in employees:
            dept = emp.department or 'Unassigned'
            dept_stats[dept] = dept_stats.get(dept, 0) + 1
        
        # Get unique departments and roles for filter dropdowns
        departments = list(set([emp.department for emp in employees if emp.department]))
        roles = list(set([emp.role for emp in employees if emp.role]))
        
        return render_template('employees.html', 
                             employees=employees, 
                             departments=departments, 
                             roles=roles,
                             total_employees=total_employees,
                             active_employees=active_employees,
                             inactive_employees=inactive_employees,
                             role_stats=role_stats,
                             dept_stats=dept_stats)
    finally:
        session.close()

@app.route('/employees/add', methods=['GET', 'POST'])
@login_required
def add_employee():
    if current_user.role not in ['admin', 'hr']:
        flash('You do not have permission to access this page.', 'error')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Check if user already exists by email or Discord ID
            email = request.form.get('email')
            discord_id = request.form.get('discord_id')
            
            existing_user = None
            if email:
                existing_user = session.query(User).filter_by(email=email).first()
            if not existing_user and discord_id:
                existing_user = session.query(User).filter_by(discord_id=discord_id).first()
            
            if existing_user:
                flash('Employee with this email or Discord ID already exists.', 'error')
                return render_template('add_employee.html')
            
            employee = User(
                discord_id=discord_id if discord_id else None,
                discord_username=request.form.get('discord_username', ''),
                name=request.form['name'],
                real_name=request.form['name'],
                email=email,
                password_hash='DISCORD_OAUTH_USER',  # Default for Discord users
                role=request.form.get('role', 'employee'),
                department=request.form.get('department'),
                join_date=datetime.strptime(request.form['join_date'], '%Y-%m-%d').date() if request.form.get('join_date') else None,
                birth_date=datetime.strptime(request.form['birth_date'], '%Y-%m-%d').date() if request.form.get('birth_date') else None,
                salary=float(request.form['salary']) if request.form.get('salary') else None,
                is_active=True
            )
            session.add(employee)
            session.commit()
            flash('Employee added successfully!', 'success')
            return redirect(url_for('employees'))
        except Exception as e:
            session.rollback()
            flash(f'Error adding employee: {str(e)}', 'error')
        finally:
            session.close()
    
    return render_template('add_employee.html')

@app.route('/employees/<int:employee_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_employee(employee_id):
    if current_user.role not in ['admin', 'hr']:
        flash('You do not have permission to edit employees.', 'error')
        return redirect(url_for('employees'))
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        
        if request.method == 'POST':
            # Update employee information
            employee.discord_id = request.form.get('discord_id')
            employee.real_name = request.form['name']
            employee.name = request.form['name']
            employee.email = request.form.get('email')
            employee.role = request.form.get('role', 'employee')
            employee.department = request.form.get('department')
            employee.join_date = datetime.strptime(request.form['join_date'], '%Y-%m-%d').date() if request.form.get('join_date') else None
            employee.birth_date = datetime.strptime(request.form['birth_date'], '%Y-%m-%d').date() if request.form.get('birth_date') else None
            employee.salary = float(request.form['salary']) if request.form.get('salary') else None
            
            # Admin can change active status
            if current_user.role == 'admin':
                employee.is_active = request.form.get('is_active') == 'on'
            
            session.commit()
            flash('Employee updated successfully!', 'success')
            return redirect(url_for('employees'))
        
        today = datetime.now().date()
        return render_template('edit_employee.html', employee=employee, today=today)
    except Exception as e:
        session.rollback()
        flash(f'Error updating employee: {str(e)}', 'error')
        return redirect(url_for('employees'))
    finally:
        session.close()

@app.route('/employees/<int:employee_id>/view')
@login_required
def view_employee(employee_id):
    if current_user.role not in ['admin', 'hr', 'management']:
        flash('You do not have permission to view employee details.', 'error')
        return redirect(url_for('employees'))
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        
        # Get additional employee statistics
        today = datetime.now().date()
        
        # Get recent attendance (last 30 days)
        from datetime import timedelta
        thirty_days_ago = today - timedelta(days=30)
        recent_attendance = session.query(Attendance).filter(
            Attendance.user_id == employee.discord_id,
            Attendance.date >= thirty_days_ago
        ).order_by(Attendance.date.desc()).limit(10).all()
        
        # Get recent leave requests
        recent_leaves = session.query(LeaveRequest).filter(
            LeaveRequest.user_id == employee.discord_id
        ).order_by(LeaveRequest.created_at.desc()).limit(5).all()
        
        # Get recent tasks
        recent_tasks = session.query(Task).filter(
            Task.assigned_to == employee.discord_id
        ).order_by(Task.updated_at.desc()).limit(5).all()
        
        return render_template('view_employee.html', 
                             employee=employee, 
                             today=today,
                             recent_attendance=recent_attendance,
                             recent_leaves=recent_leaves,
                             recent_tasks=recent_tasks)
    finally:
        session.close()

@app.route('/employees/<int:employee_id>/delete', methods=['POST'])
@login_required
def delete_employee(employee_id):
    if current_user.role not in ['admin', 'hr']:
        return jsonify({'success': False, 'message': 'Permission denied'}), 403
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        # Soft delete - deactivate instead of hard delete
        employee.is_active = False
        session.commit()
        return jsonify({'success': True, 'message': 'Employee deactivated successfully'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'message': f'Error deactivating employee: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/employees/<int:employee_id>/toggle_status', methods=['POST'])
@login_required
def toggle_employee_status(employee_id):
    """Toggle employee active/inactive status (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Permission denied'}), 403
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        # Toggle status
        employee.is_active = not employee.is_active
        status_text = 'activated' if employee.is_active else 'deactivated'
        
        session.commit()
        return jsonify({
            'success': True, 
            'message': f'Employee {status_text} successfully',
            'new_status': employee.is_active
        })
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'message': f'Error updating employee status: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/employees/<int:employee_id>/change_role', methods=['POST'])
@login_required
def change_employee_role(employee_id):
    """Change employee role (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'success': False, 'message': 'Permission denied'}), 403
    
    data = request.get_json()
    new_role = data.get('role')
    
    if new_role not in ['employee', 'hr', 'management', 'admin']:
        return jsonify({'success': False, 'message': 'Invalid role specified'}), 400
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        old_role = employee.role
        employee.role = new_role
        session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'Role changed from {old_role} to {new_role}',
            'old_role': old_role,
            'new_role': new_role
        })
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'message': f'Error changing role: {str(e)}'}), 500
    finally:
        session.close()

# Task Management
@app.route('/tasks')
@login_required
def tasks():
    session = get_db_session()
    try:
        if current_user.role in ['admin', 'hr', 'management']:
            tasks = session.query(Task).join(Project).all()
        else:
            tasks = session.query(Task).join(Project).filter_by(assigned_to=current_user.discord_id).all()
        
        # Add display names for better UI and convert to JSON-serializable format
        task_data = []
        for task in tasks:
            task_dict = {
                'task': {
                    'id': task.id,
                    'title': task.title,
                    'description': task.description,
                    'status': task.status,
                    'priority': task.priority,
                    'assigned_to': task.assigned_to,
                    'created_by': task.created_by,
                    'points': task.points,
                    'project_id': task.project_id,
                    'deadline': task.deadline.isoformat() if task.deadline else None,
                    'created_at': task.created_at.isoformat() if task.created_at else None,
                    'updated_at': task.updated_at.isoformat() if task.updated_at else None
                },
                'assigned_to_name': get_user_display_name(session, task.assigned_to),
                'created_by_name': get_user_display_name(session, task.created_by),
                'project_name': task.project.name if task.project else 'Unknown Project'
            }
            task_data.append(task_dict)
        
        # Get employees for assignment dropdown - convert to JSON-serializable format
        employees_query = session.query(User).filter_by(is_active=True).all()
        employees = []
        for emp in employees_query:
            employees.append({
                'id': emp.id,
                'discord_id': emp.discord_id,
                'name': emp.name,
                'real_name': emp.real_name,
                'role': emp.role,
                'web_display_name': emp.web_display_name
            })
        
        # Get projects for filtering and task creation
        projects = session.query(Project).filter(Project.status.in_(['planning', 'active'])).all()
        
        return render_template('tasks.html', task_data=task_data, employees=employees, projects=projects)
    finally:
        session.close()

@app.route('/tasks/add', methods=['GET', 'POST'])
@login_required
def add_task():
    if current_user.role not in ['admin', 'hr', 'management']:
        flash('You do not have permission to create tasks.', 'error')
        return redirect(url_for('tasks'))
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Validate project selection
            project_id = request.form.get('project_id')
            if not project_id:
                flash('Please select a project for this task.', 'error')
                return redirect(url_for('add_task'))
            
            # Verify project exists and is active
            project = session.query(Project).filter_by(id=int(project_id)).first()
            if not project:
                flash('Selected project not found.', 'error')
                return redirect(url_for('add_task'))
            
            if project.status not in ['planning', 'active']:
                flash('Tasks can only be added to active or planning projects.', 'error')
                return redirect(url_for('add_task'))
            
            task = Task(
                title=request.form['title'],
                description=request.form.get('description'),
                assigned_to=request.form.get('assigned_to'),
                deadline=datetime.strptime(request.form['deadline'], '%Y-%m-%dT%H:%M') if request.form.get('deadline') else None,
                priority=request.form.get('priority', 'medium'),
                points=int(request.form.get('points', 0)),
                project_id=int(project_id),
                created_by=current_user.discord_id or str(current_user.id)
            )
            session.add(task)
            session.commit()
            
            # Update project progress
            project.calculate_progress(session)
            
            # Activity logging removed - previously logged task creation
            # Send Discord notification to assignee if assigned
            if task.assigned_to:
                try:
                    deadline_str = task.deadline.strftime('%B %d, %Y at %I:%M %p') if task.deadline else 'No deadline set'
                    send_task_assignment_notification(
                        task.assigned_to,
                        task.title,
                        task.description or 'No description provided',
                        deadline_str,
                        task.priority,
                        project.name  # Include project name in notification
                    )
                    
                    # Activity logging removed - previously logged task assignment
                except Exception as e:
                    logger.warning(f"Failed to send Discord notification: {e}")
            
            flash(f'Task created successfully in project "{project.name}"! Discord notification sent to assignee.', 'success')
            return redirect(url_for('tasks'))
        except Exception as e:
            session.rollback()
            flash(f'Error creating task: {str(e)}', 'error')
        finally:
            session.close()
    
    # Get employees and projects for dropdowns
    session = get_db_session()
    try:
        employees = session.query(User).filter_by(is_active=True).all()
        projects = session.query(Project).filter(Project.status.in_(['planning', 'active'])).all()
        
        if not projects:
            flash('No active projects available. Please create a project first before adding tasks.', 'warning')
            return redirect(url_for('projects'))
        
        return render_template('add_task.html', employees=employees, projects=projects)
    finally:
        session.close()

# Leave Management
@app.route('/leaves')
@login_required
def leaves():
    session = get_db_session()
    try:
        if current_user.role in ['admin', 'hr', 'management']:
            leaves = session.query(LeaveRequest).order_by(LeaveRequest.created_at.desc()).all()
        else:
            leaves = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id).order_by(LeaveRequest.created_at.desc()).all()
        
        # Add user names to each leave request
        for leave in leaves:
            leave.user_name = leave.get_user_name(session)
            if leave.approved_by:
                leave.approved_by_name = leave.get_approved_by_name(session)
            else:
                leave.approved_by_name = None
        
        return render_template('leaves.html', leaves=leaves)
    finally:
        session.close()

@app.route('/leaves/request', methods=['GET', 'POST'])
@login_required
def request_leave():
    session = get_db_session()
    try:
        if request.method == 'POST':
            leave_request = LeaveRequest(
                user_id=current_user.discord_id or str(current_user.id),
                start_date=datetime.strptime(request.form['start_date'], '%Y-%m-%d'),
                end_date=datetime.strptime(request.form['end_date'], '%Y-%m-%d'),
                reason=request.form['reason']
            )
            session.add(leave_request)
            session.commit()
            
            # User stats update removed - previously updated user statistics
            flash('Leave request submitted successfully!', 'success')
            return redirect(url_for('leaves'))
        
        # For GET request, get user's leave statistics
        user_id = current_user.discord_id or str(current_user.id)
        
        # Update stats to ensure they're current
        # User stats update removed - previously calculated user statistics
        user_stats = {'leave_days_used': 0, 'leave_days_total': 21}  # Simple default stats
        return render_template('request_leave.html', user_stats=user_stats)
        
    except Exception as e:
        if request.method == 'POST':
            session.rollback()
            flash(f'Error submitting leave request: {str(e)}', 'error')
        return render_template('request_leave.html')
    finally:
        session.close()

# Attendance
@app.route('/attendance')
@login_required
def attendance():
    session = get_db_session()
    try:
        if current_user.role in ['admin', 'hr', 'management']:
            attendance_records = session.query(Attendance).order_by(Attendance.date.desc()).limit(100).all()
        else:
            attendance_records = session.query(Attendance).filter_by(user_id=current_user.discord_id).order_by(Attendance.date.desc()).limit(50).all()
        
        # Add user names to attendance records
        for record in attendance_records:
            record.user_name = get_user_display_name(session, record.user_id)
        
        # Get today's attendance record for current user
        today_attendance = None
        if current_user.discord_id:
            today_attendance = session.query(Attendance).filter_by(
                user_id=current_user.discord_id,
                date=get_ist_now().date()
            ).first()
        
        # Get all users for HR manual attendance management
        all_users = []
        if current_user.role in ['admin', 'hr', 'management']:
            all_users = session.query(User).filter_by(is_active=True).order_by(User.name).all()
        
        return render_template('attendance.html', 
                             attendance_records=attendance_records,
                             today_attendance=today_attendance,
                             all_users=all_users)
    finally:
        session.close()

@app.route('/api/attendance/checkin', methods=['POST'])
@login_required
def api_checkin():
    """API endpoint for employee clock in"""
    session = get_db_session()
    try:
        current_time = get_ist_now()
        today = current_time.date()
        
        # Check if already checked in today
        existing_record = session.query(Attendance).filter(
            Attendance.user_id == current_user.discord_id,
            Attendance.date == today
        ).first()
        
        if existing_record and existing_record.check_in:
            return jsonify({
                'success': False, 
                'error': f'Already checked in today at {format_ist_time(existing_record.check_in)}'
            }), 400
        
        if not existing_record:
            attendance = Attendance(
                user_id=current_user.discord_id,
                date=today,
                check_in=current_time
            )
            session.add(attendance)
        else:
            existing_record.check_in = current_time
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Successfully checked in at {format_ist_time(current_time)}',
            'check_in_time': format_ist_time(current_time)
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error in check-in: {e}")
        return jsonify({'success': False, 'error': 'Failed to record check-in'}), 500
    finally:
        session.close()

@app.route('/api/attendance/checkout', methods=['POST'])
@login_required
def api_checkout():
    """API endpoint for employee clock out"""
    session = get_db_session()
    try:
        current_time = get_ist_now()
        today = current_time.date()
        
        # Get today's attendance record
        attendance = session.query(Attendance).filter(
            Attendance.user_id == current_user.discord_id,
            Attendance.date == today
        ).first()
        
        if not attendance or not attendance.check_in:
            return jsonify({
                'success': False,
                'error': 'No check-in record found for today. Please check in first.'
            }), 400
        
        if attendance.check_out:
            return jsonify({
                'success': False,
                'error': f'Already checked out today at {format_ist_time(attendance.check_out)}'
            }), 400
        
        attendance.check_out = current_time
        
        # Calculate total hours
        check_in_time = attendance.check_in
        if not check_in_time.tzinfo:
            # Make check_in timezone aware if it isn't already
            ist_tz = get_ist_now().tzinfo
            check_in_time = ist_tz.localize(check_in_time)
        
        duration = current_time - check_in_time
        attendance.total_hours = round(duration.total_seconds() / 3600, 2)
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Successfully checked out at {format_ist_time(current_time)}',
            'check_out_time': format_ist_time(current_time),
            'total_hours': f'{attendance.total_hours:.1f}h'
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error in check-out: {e}")
        return jsonify({'success': False, 'error': 'Failed to record check-out'}), 500
    finally:
        session.close()

@app.route('/api/attendance/manual', methods=['POST'])
@login_required
def api_manual_attendance():
    """API endpoint for HR to manually add/edit attendance records"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    user_id = data.get('user_id')
    date_str = data.get('date')
    check_in_str = data.get('check_in_time')
    check_out_str = data.get('check_out_time')
    
    if not user_id or not date_str:
        return jsonify({'success': False, 'error': 'User ID and date are required'}), 400
    
    session = get_db_session()
    try:
        from datetime import datetime, date, time
        
        # Parse date
        attendance_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
        # Parse times
        check_in_time = None
        check_out_time = None
        
        if check_in_str:
            check_in_time_obj = datetime.strptime(check_in_str, '%H:%M').time()
            check_in_time = get_ist_now().replace(
                year=attendance_date.year,
                month=attendance_date.month,
                day=attendance_date.day,
                hour=check_in_time_obj.hour,
                minute=check_in_time_obj.minute,
                second=0,
                microsecond=0
            )
        
        if check_out_str:
            check_out_time_obj = datetime.strptime(check_out_str, '%H:%M').time()
            check_out_time = get_ist_now().replace(
                year=attendance_date.year,
                month=attendance_date.month,
                day=attendance_date.day,
                hour=check_out_time_obj.hour,
                minute=check_out_time_obj.minute,
                second=0,
                microsecond=0
            )
        
        # Check if record already exists
        existing_record = session.query(Attendance).filter(
            Attendance.user_id == user_id,
            Attendance.date == attendance_date
        ).first()
        
        if existing_record:
            # Update existing record
            if check_in_time:
                existing_record.check_in = check_in_time
            if check_out_time:
                existing_record.check_out = check_out_time
            attendance = existing_record
        else:
            # Create new record
            attendance = Attendance(
                user_id=user_id,
                date=attendance_date,
                check_in=check_in_time,
                check_out=check_out_time
            )
            session.add(attendance)
        
        # Calculate total hours if both times are provided
        if attendance.check_in and attendance.check_out:
            duration = attendance.check_out - attendance.check_in
            attendance.total_hours = round(duration.total_seconds() / 3600, 2)
        
        attendance.updated_at = get_ist_now()
        session.commit()
        
        # Get user name for response
        user = session.query(User).filter_by(discord_id=user_id).first()
        user_name = user.name if user else 'Unknown User'
        
        return jsonify({
            'success': True,
            'message': f'Attendance record for {user_name} on {attendance_date.strftime("%Y-%m-%d")} has been {"updated" if existing_record else "created"} successfully'
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'error': 'Invalid date or time format'}), 400
    except Exception as e:
        session.rollback()
        logger.error(f"Error in manual attendance: {e}")
        return jsonify({'success': False, 'error': 'Failed to save attendance record'}), 500
    finally:
        session.close()

@app.route('/api/attendance/status', methods=['GET'])
@login_required
def api_attendance_status():
    """API endpoint to get current user's attendance status for today"""
    session = get_db_session()
    try:
        today = get_ist_now().date()
        attendance = session.query(Attendance).filter(
            Attendance.user_id == current_user.discord_id,
            Attendance.date == today
        ).first()
        
        status = {
            'has_checked_in': bool(attendance and attendance.check_in),
            'has_checked_out': bool(attendance and attendance.check_out),
            'check_in_time': format_ist_time(attendance.check_in) if attendance and attendance.check_in else None,
            'check_out_time': format_ist_time(attendance.check_out) if attendance and attendance.check_out else None,
            'total_hours': f'{attendance.total_hours:.1f}h' if attendance and attendance.total_hours else '0.0h'
        }
        
        return jsonify({'success': True, 'status': status})
        
    except Exception as e:
        logger.error(f"Error getting attendance status: {e}")
        return jsonify({'success': False, 'error': 'Failed to get attendance status'}), 500
    finally:
        session.close()

# Payroll
@app.route('/payroll')
@login_required
def payroll():
    if current_user.role not in ['admin', 'hr', 'management']:
        flash('You do not have permission to access payroll information.', 'error')
        return redirect(url_for('dashboard'))
    
    session = get_db_session()
    try:
        # Get salary slips as payroll records (since they contain all the data we need)
        from models.database import SalarySlip
        salary_slips = session.query(SalarySlip).join(User, SalarySlip.user_id == User.discord_id).order_by(SalarySlip.created_at.desc()).all()
        
        # Convert salary slips to payroll-like objects for template compatibility
        payroll_records = []
        for slip in salary_slips:
            # Create a simple object that mimics payroll structure
            class PayrollRecord:
                def __init__(self, salary_slip):
                    self.id = salary_slip.id
                    self.user = salary_slip.user
                    self.user_id = salary_slip.user_id
                    self.month = salary_slip.pay_period_month
                    self.year = salary_slip.pay_period_year
                    self.net_salary = salary_slip.net_salary
                    self.status = salary_slip.status or 'generated'
                    self.created_at = salary_slip.created_at
                    self.salary_slip = salary_slip
                    
                @property
                def pay_period(self):
                    from datetime import datetime
                    return datetime(self.year, self.month, 1)
                
                @property
                def payment_date(self):
                    # For now, return None - we can add this to salary slip JSON later if needed
                    return None
            
            payroll_records.append(PayrollRecord(slip))
        
        return render_template('payroll.html', 
                             payroll_records=payroll_records)
    finally:
        session.close()

@app.route('/api/employee-payroll-details/<user_id>')
@login_required
def get_employee_payroll_details(user_id):
    """Get employee payroll details for editing"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        # Get user details
        user = session.query(User).filter_by(discord_id=user_id).first()
        if not user:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        # Get the last payroll record for this employee
        latest_payroll = session.query(Payroll).filter_by(user_id=str(user_id)).order_by(Payroll.created_at.desc()).first()
        
        # Use last entered values or defaults
        if latest_payroll:
            earnings = latest_payroll.get_earnings_data()
            deductions = latest_payroll.get_deductions_data()
            paid_days = latest_payroll.paid_days
            lop_days = latest_payroll.lop_days
        else:
            # Default values for new employees
            earnings = {
                'basic_salary': 0.0,
                'house_rent_allowance': 0.0,
                'conveyance_allowance': 0.0,
                'medical_allowance': 0.0,
                'special_allowance': 0.0,
                'other_allowances': 0.0,
                'bonus': 0.0,
                'arrear': 0.0,
                'incentive': 0.0
            }
            deductions = {
                'provident_fund': 0.0,
                'esi': 0.0,
                'income_tax': 0.0,
                'tds': 0.0,
                'professional_tax': 0.0,
                'loan_deduction': 0.0,
                'other_deductions': 0.0
            }
            paid_days = 30
            lop_days = 0
        
        # Return comprehensive employee data
        return jsonify({
            'success': True,
            'employee': {
                'name': user.name,
                'employee_id': f'EMP{user.id:04d}',
                'email': user.email,
                'department': user.department,
            },
            'earnings': earnings,
            'deductions': deductions,
            'attendance': {
                'paid_days': paid_days,
                'lop_days': lop_days
            }
        })
        
    except Exception as e:
        logger.error(f"Error fetching employee payroll details: {e}")
        return jsonify({'success': False, 'error': 'Failed to fetch employee details'}), 500
    finally:
        session.close()

@app.route('/api/save-payroll', methods=['POST'])
@login_required
def save_payroll():
    """Save or update payroll record"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    user_id = data.get('user_id')
    month = data.get('month')
    year = data.get('year')
    
    if not all([user_id, month, year]):
        return jsonify({'success': False, 'error': 'Missing required fields'}), 400
    
    session = get_db_session()
    try:
        # Check if payroll record already exists for this employee and period
        existing_payroll = session.query(Payroll).filter_by(
            user_id=user_id,
            month=month,
            year=year
        ).first()
        
        if existing_payroll:
            # Update existing record
            payroll = existing_payroll
        else:
            # Create new record
            payroll = Payroll(
                user_id=user_id,
                month=month,
                year=year
            )
            session.add(payroll)
        
        # Collect earnings data
        earnings_data = {}
        deductions_data = {}
        
        # Extract earnings and deductions from form data
        earnings_fields = ['basic_salary', 'house_rent_allowance', 'conveyance_allowance', 
                          'medical_allowance', 'special_allowance', 'other_allowances', 
                          'bonus', 'arrear', 'incentive']
        
        deductions_fields = ['provident_fund', 'esi', 'income_tax', 'tds', 
                           'professional_tax', 'loan_deduction', 'other_deductions']
        
        for field in earnings_fields:
            earnings_data[field] = float(data.get(field, 0))
        
        for field in deductions_fields:
            deductions_data[field] = float(data.get(field, 0))
        
        # Set the data
        payroll.set_earnings_data(earnings_data)
        payroll.set_deductions_data(deductions_data)
        
        # Set attendance details
        payroll.paid_days = int(data.get('paid_days', 30))
        payroll.lop_days = int(data.get('lop_days', 0))
        
        # Set status
        payroll.status = data.get('status', 'pending')
        
        # Calculate totals
        payroll.calculate_totals()
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Payroll record saved successfully',
            'payroll_id': payroll.id
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error saving payroll: {e}")
        return jsonify({'success': False, 'error': 'Failed to save payroll record'}), 500
    finally:
        session.close()

@app.route('/api/payroll/<int:salary_slip_id>/status', methods=['POST'])
@login_required
def update_payroll_status(salary_slip_id):
    """Update salary slip status (which acts as payroll status)"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    new_status = data.get('status')
    
    if new_status not in ['generated', 'processed', 'paid']:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400
    
    session = get_db_session()
    try:
        from models.database import SalarySlip
        salary_slip = session.query(SalarySlip).filter_by(id=salary_slip_id).first()
        if not salary_slip:
            return jsonify({'success': False, 'error': 'Salary slip not found'}), 404
        
        # Update status
        salary_slip.status = new_status
        
        # Get existing earnings snapshot and add status tracking
        earnings_data = salary_slip.get_earnings_data()
        if not isinstance(earnings_data, dict):
            earnings_data = {}
        
        # Add status tracking to the JSON data
        earnings_data['payment_status'] = new_status
        earnings_data['last_updated_by'] = current_user.discord_id
        earnings_data['last_updated_at'] = get_ist_now().isoformat()
        
        # Set processed date and user if marking as processed
        if new_status == 'processed':
            earnings_data['processed_by'] = current_user.discord_id
            earnings_data['processed_date'] = get_ist_now().isoformat()
        
        # Set payment date if marking as paid
        if new_status == 'paid':
            from datetime import date
            earnings_data['payment_date'] = date.today().isoformat()
            earnings_data['paid_by'] = current_user.discord_id
            earnings_data['paid_date'] = get_ist_now().isoformat()
        
        # Update the earnings snapshot with the new data
        import json
        salary_slip.earnings_snapshot = json.dumps(earnings_data)
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Salary slip status updated to {new_status}'
        })
        
    except Exception as e:
        session.rollback()
        app.logger.error(f"Error updating salary slip status: {e}")
        return jsonify({'success': False, 'error': 'Failed to update status'}), 500
    finally:
        session.close()

@app.route('/salary-slip')
@login_required
def salary_slip():
    month = request.args.get('month', datetime.now().month)
    year = request.args.get('year', datetime.now().year)
    
    session = get_db_session()
    try:
        payroll_record = session.query(Payroll).filter_by(
            user_id=current_user.discord_id,
            month=int(month),
            year=int(year)
        ).first()
        
        return render_template('salary_slip.html', payroll=payroll_record, month=month, year=year)
    finally:
        session.close()

# Salary Slip Generator Routes
@app.route('/salary-slip-generator')
@login_required
def salary_slip_generator():
    """Main salary slip generator page for HR"""
    if current_user.role not in ['admin', 'hr', 'management']:
        flash('You do not have permission to access salary slip generator.', 'error')
        return redirect(url_for('dashboard'))
    
    session = get_db_session()
    try:
        # Get all active employees
        employees = session.query(User).filter_by(is_active=True).order_by(User.name).all()
        
        # Get default template
        default_template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        if not default_template:
            # Create default template if none exists
            default_template = SalarySlipTemplate(
                template_name='Default Template',
                company_name='Your Company Name',
                company_address='Your Company Address',
                is_default=True
            )
            session.add(default_template)
            session.commit()
        
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 10  # Show 10 records per page
        
        # Get recent salary slips with pagination
        recent_slips_query = session.query(SalarySlip).order_by(
            SalarySlip.created_at.desc()
        )
        
        # Calculate pagination
        total_slips = recent_slips_query.count()
        total_pages = (total_slips + per_page - 1) // per_page  # Ceiling division
        offset = (page - 1) * per_page
        
        recent_slips = recent_slips_query.offset(offset).limit(per_page).all()
        
        # Add user names to recent slips
        for slip in recent_slips:
            slip.user_name = get_user_display_name(session, slip.user_id)
        
        # Pagination info
        pagination = {
            'page': page,
            'per_page': per_page,
            'total': total_slips,
            'total_pages': total_pages,
            'has_prev': page > 1,
            'has_next': page < total_pages,
            'prev_num': page - 1 if page > 1 else None,
            'next_num': page + 1 if page < total_pages else None
        }
        
        # Get current month and year for form defaults
        from datetime import datetime
        current_date = datetime.now()
        
        return render_template('salary_slip_generator.html', 
                             users=employees,  # Updated to match template
                             employees=employees,  # Keep for backward compatibility
                             template=default_template,
                             recent_slips=recent_slips,
                             pagination=pagination,
                             current_month=current_date.month,
                             current_year=current_date.year)
    finally:
        session.close()

@app.route('/api/employee-salary-details/<user_id>')
@login_required
def get_employee_salary_details(user_id):
    """Get employee salary details for editing"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        # Get or create employee salary details
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Get user details
        user = session.query(User).filter_by(discord_id=user_id).first()
        if not user:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        # Get the last entered attendance values for this employee
        # Check if there's a recent salary slip with attendance data
        from datetime import datetime
        latest_slip = session.query(SalarySlip).filter_by(user_id=str(user_id)).order_by(SalarySlip.created_at.desc()).first()
        
        # Use last entered values or defaults
        if latest_slip:
            paid_days = latest_slip.paid_days
            lop_days = latest_slip.lop_days
        else:
            # Default values for new employees
            paid_days = 30
            lop_days = 0
        
        # Return comprehensive employee data
        return jsonify({
            'success': True,
            'employee': {
                'name': user.name,
                'employee_id': salary_details.employee_id or f'EMP{user.id:04d}',
                'email': user.email,
                'department': salary_details.department or user.department,
                'designation': salary_details.designation,
                'join_date': user.join_date.isoformat() if user.join_date else None
            },
            'bank_details': {
                'bank_name': salary_details.bank_name,
                'bank_account_number': salary_details.bank_account_number,
                'ifsc_code': salary_details.ifsc_code,
                'micr_code': salary_details.micr_code
            },
            'earnings': salary_details.get_earnings_data(),
            'deductions': salary_details.get_deductions_data(),
            'attendance': {
                'paid_days': paid_days,
                'lop_days': lop_days
            }
        })
        
    except Exception as e:
        logger.error(f"Error fetching employee salary details: {e}")
        return jsonify({'success': False, 'error': 'Failed to fetch employee details'}), 500
    finally:
        session.close()

@app.route('/api/company-template')
@login_required
def get_company_template():
    """Get current company template data"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        if template:
            return jsonify({
                'success': True,
                'template': {
                    'company_name': template.company_name,
                    'company_address': template.company_address
                }
            })
        else:
            # Return default values
            return jsonify({
                'success': True,
                'template': {
                    'company_name': 'Motion Modexys Private Limited',
                    'company_address': 'New Lohamandi Harmada Jaipur Rajasthan 302017 India'
                }
            })
    except Exception as e:
        logger.error(f"Error fetching company template: {e}")
        return jsonify({'success': False, 'error': 'Failed to fetch company template'}), 500
    finally:
        session.close()

@app.route('/api/save-company-template', methods=['POST'])
@login_required
def save_company_template():
    """Save or update company template data"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    company_name = data.get('company_name', '').strip()
    company_address = data.get('company_address', '').strip()
    
    if not company_name:
        return jsonify({'success': False, 'error': 'Company name is required'}), 400
    
    session = get_db_session()
    try:
        # Get or create default template
        template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        if not template:
            template = SalarySlipTemplate(
                template_name='Default Template',
                is_default=True
            )
            session.add(template)
        
        # Update template data
        template.company_name = company_name
        template.company_address = company_address
        template.updated_at = get_ist_now()
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Company template saved successfully'
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error saving company template: {e}")
        return jsonify({'success': False, 'error': 'Failed to save company template'}), 500
    finally:
        session.close()

@app.route('/api/save-employee-salary-details', methods=['POST'])
@login_required
def save_employee_salary_details():
    """Save employee salary details"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    user_id = data.get('user_id')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID is required'}), 400
    
    session = get_db_session()
    try:
        # Get or create employee salary details
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Update employee details
        employee_data = data.get('employee', {})
        salary_details.employee_id = employee_data.get('employee_id')
        salary_details.designation = employee_data.get('designation')
        salary_details.department = employee_data.get('department')
        
        # Update bank details
        bank_data = data.get('bank_details', {})
        salary_details.bank_name = bank_data.get('bank_name')
        salary_details.bank_account_number = bank_data.get('bank_account_number')
        salary_details.ifsc_code = bank_data.get('ifsc_code')
        salary_details.micr_code = bank_data.get('micr_code')
        
        # Update earnings using JSON storage
        earnings_data = data.get('earnings', {})
        # Convert string values to float for calculation
        for key, value in earnings_data.items():
            if isinstance(value, str):
                earnings_data[key] = float(value) if value else 0.0
        salary_details.set_earnings_data(earnings_data)
        
        # Update deductions using JSON storage
        deductions_data = data.get('deductions', {})
        # Convert string values to float for calculation
        for key, value in deductions_data.items():
            if isinstance(value, str):
                deductions_data[key] = float(value) if value else 0.0
        salary_details.set_deductions_data(deductions_data)
        
        # Calculate totals
        salary_details.calculate_totals()
        salary_details.updated_at = get_ist_now()
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Employee salary details saved successfully',
            'totals': {
                'gross_earnings': salary_details.gross_earnings,
                'total_deductions': salary_details.total_deductions,
                'net_salary': salary_details.net_salary
            }
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error saving employee salary details: {e}")
        return jsonify({'success': False, 'error': 'Failed to save employee details'}), 500
    finally:
        session.close()

@app.route('/api/generate-salary-slip', methods=['POST'])
@login_required
def generate_salary_slip():
    """Generate salary slip from dynamic form data"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    user_id = data.get('user_id')
    pay_period_month = int(data.get('pay_period_month', 0))
    pay_period_year = int(data.get('pay_period_year', 0))
    
    if not all([user_id, pay_period_month, pay_period_year]):
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    session = get_db_session()
    try:
        from datetime import datetime, date
        
        # Get or create employee salary details first
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Update employee details from form data
        salary_details.employee_id = data.get('employee_id', salary_details.employee_id)
        salary_details.designation = data.get('designation', salary_details.designation)
        salary_details.department = data.get('department', salary_details.department)
        
        # Bank details
        salary_details.bank_name = data.get('bank_name', salary_details.bank_name)
        salary_details.bank_account_number = data.get('bank_account_number', salary_details.bank_account_number)
        salary_details.ifsc_code = data.get('ifsc_code', salary_details.ifsc_code)
        salary_details.micr_code = data.get('micr_code', salary_details.micr_code)
        
        # Earnings - collect from form data
        earnings_data = {
            'basic_salary': float(data.get('basic_salary', 0)),
            'house_rent_allowance': float(data.get('house_rent_allowance', 0)),
            'conveyance_allowance': float(data.get('conveyance_allowance', 0)),
            'medical_allowance': float(data.get('medical_allowance', 0)),
            'special_allowance': float(data.get('special_allowance', 0)),
            'other_allowances': float(data.get('other_allowances', 0)),
            'bonus': float(data.get('bonus', 0)),
            'arrear': float(data.get('arrear', 0)),
            'incentive': float(data.get('incentive', 0))
        }
        salary_details.set_earnings_data(earnings_data)
        
        # Deductions - collect from form data
        deductions_data = {
            'provident_fund': float(data.get('provident_fund', 0)),
            'esi': float(data.get('esi', 0)),
            'income_tax': float(data.get('income_tax', 0)),
            'tds': float(data.get('tds', 0)),
            'professional_tax': float(data.get('professional_tax', 0)),
            'loan_deduction': float(data.get('loan_deduction', 0)),
            'other_deductions': float(data.get('other_deductions', 0))
        }
        salary_details.set_deductions_data(deductions_data)
        
        # Calculate totals
        salary_details.calculate_totals()
        
        # Check if salary slip already exists for this period
        existing_slip = session.query(SalarySlip).filter_by(
            user_id=str(user_id),
            pay_period_month=pay_period_month,
            pay_period_year=pay_period_year
        ).first()
        
        if existing_slip:
            # Update existing slip with new data
            salary_slip = existing_slip
            app.logger.info(f"Updating existing salary slip {salary_slip.id}")
        else:
            # Create new salary slip
            salary_slip = SalarySlip(
                user_id=str(user_id),
                employee_salary_details_id=salary_details.id,
                pay_period_month=pay_period_month,
                pay_period_year=pay_period_year,
                pay_date=date.today(),
                generated_by=current_user.discord_id or str(current_user.id)
            )
            session.add(salary_slip)
        
        # Update attendance details
        salary_slip.paid_days = int(data.get('paid_days', 30))
        salary_slip.lop_days = int(data.get('lop_days', 0))
        
        # Store salary data as JSON snapshots (flexible and future-proof)
        import json
        salary_slip.earnings_snapshot = json.dumps(earnings_data)
        salary_slip.deductions_snapshot = json.dumps(deductions_data)
        
        # Copy calculated totals
        salary_slip.gross_earnings = salary_details.gross_earnings
        salary_slip.total_deductions = salary_details.total_deductions
        salary_slip.net_salary = salary_details.net_salary
        
        session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Salary slip generated successfully',
            'slip_id': salary_slip.id,
            'net_salary': salary_slip.net_salary,
            'pdf_url': url_for('download_salary_slip_pdf', slip_id=salary_slip.id)
        })
        
    except Exception as e:
        session.rollback()
        app.logger.error(f"Error generating salary slip: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        session.close()

@app.route('/api/preview-salary-slip', methods=['POST'])
@login_required
def preview_salary_slip():
    """Preview salary slip with current form data without saving"""
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    user_id = data.get('user_id')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID is required'}), 400
    
    session = get_db_session()
    try:
        from datetime import datetime, date
        
        # Get user details
        user = session.query(User).filter_by(discord_id=str(user_id)).first()
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # Get or create employee salary details
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Process form data for preview (don't save to database)
        preview_data = {
            'employee': {
                'name': user.display_name,
                'employee_id': data.get('employee_id', f'EMP{user.id:04d}'),
                'email': user.email or '',
                'department': data.get('department', salary_details.department or user.department),
                'designation': data.get('designation', salary_details.designation),
                'join_date': user.join_date.isoformat() if user.join_date else None
            },
            'bank_details': {
                'bank_name': data.get('bank_name', salary_details.bank_name),
                'bank_account_number': data.get('bank_account_number', salary_details.bank_account_number),
                'ifsc_code': data.get('ifsc_code', salary_details.ifsc_code),
                'micr_code': data.get('micr_code', salary_details.micr_code)
            },
            'pay_period': {
                'month': int(data.get('pay_period_month', datetime.now().month)),
                'year': int(data.get('pay_period_year', datetime.now().year)),
                'pay_date': date.today().isoformat()
            },
            'attendance': {
                'paid_days': int(data.get('paid_days', 30)),
                'lop_days': int(data.get('lop_days', 0))
            }
        }
        
        # Process earnings
        earnings_data = {
            'basic_salary': float(data.get('basic_salary', 0)),
            'house_rent_allowance': float(data.get('house_rent_allowance', 0)),
            'conveyance_allowance': float(data.get('conveyance_allowance', 0)),
            'medical_allowance': float(data.get('medical_allowance', 0)),
            'special_allowance': float(data.get('special_allowance', 0)),
            'other_allowances': float(data.get('other_allowances', 0)),
            'bonus': float(data.get('bonus', 0)),
            'arrear': float(data.get('arrear', 0)),
            'incentive': float(data.get('incentive', 0))
        }
        
        # Process deductions
        deductions_data = {
            'provident_fund': float(data.get('provident_fund', 0)),
            'esi': float(data.get('esi', 0)),
            'income_tax': float(data.get('income_tax', 0)),
            'tds': float(data.get('tds', 0)),
            'professional_tax': float(data.get('professional_tax', 0)),
            'loan_deduction': float(data.get('loan_deduction', 0)),
            'other_deductions': float(data.get('other_deductions', 0))
        }
        
        # Calculate totals
        gross_earnings = sum(earnings_data.values())
        total_deductions = sum(deductions_data.values())
        net_salary = gross_earnings - total_deductions
        
        # Format earnings and deductions for display
        earnings_breakdown = {}
        for key, value in earnings_data.items():
            if value > 0:  # Only include non-zero values
                display_name = key.replace('_', ' ').title()
                earnings_breakdown[display_name] = value
        
        deductions_breakdown = {}
        for key, value in deductions_data.items():
            if value > 0:  # Only include non-zero values
                display_name = key.replace('_', ' ').title()
                deductions_breakdown[display_name] = value
        
        # Get company template
        template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        company_name = template.company_name if template else "Your Company Name"
        
        preview_data.update({
            'earnings': earnings_breakdown,
            'deductions': deductions_breakdown,
            'totals': {
                'gross_earnings': gross_earnings,
                'total_deductions': total_deductions,
                'net_salary': net_salary
            },
            'company_name': company_name,
            'amount_in_words': number_to_words(net_salary)
        })
        
        return jsonify({
            'success': True,
            'preview_data': preview_data
        })
        
    except Exception as e:
        app.logger.error(f"Error generating salary slip preview: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/salary-slip/view/<int:slip_id>')
@login_required
def view_salary_slip(slip_id):
    """View generated salary slip"""
    session = get_db_session()
    try:
        salary_slip = session.query(SalarySlip).filter_by(id=slip_id).first()
        if not salary_slip:
            flash('Salary slip not found.', 'error')
            return redirect(url_for('salary_slip_generator'))
        
        # Check permissions
        if current_user.role not in ['admin', 'hr', 'management'] and salary_slip.user_id != current_user.discord_id:
            flash('You do not have permission to view this salary slip.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get employee details
        user = session.query(User).filter_by(discord_id=salary_slip.user_id).first()
        employee_details = session.query(EmployeeSalaryDetails).filter_by(id=salary_slip.employee_salary_details_id).first()
        
        # Get company template
        template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        
        return render_template('salary_slip_view.html', 
                             salary_slip=salary_slip,
                             user=user,
                             employee_details=employee_details,
                             template=template)
    finally:
        session.close()

@app.route('/salary-slip/pdf/<int:slip_id>')
@login_required
def download_salary_slip_pdf(slip_id):
    """Generate and download salary slip as PDF"""
    session = get_db_session()
    try:
        salary_slip = session.query(SalarySlip).filter_by(id=slip_id).first()
        if not salary_slip:
            flash('Salary slip not found.', 'error')
            return redirect(url_for('salary_slip_generator'))
        
        # Check permissions
        if current_user.role not in ['admin', 'hr', 'management'] and salary_slip.user_id != current_user.discord_id:
            flash('You do not have permission to download this salary slip.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get employee details
        user = session.query(User).filter_by(discord_id=salary_slip.user_id).first()
        employee_details = session.query(EmployeeSalaryDetails).filter_by(id=salary_slip.employee_salary_details_id).first()
        
        # Get company template
        template = session.query(SalarySlipTemplate).filter_by(is_default=True).first()
        
        # Generate PDF from the same HTML template used for viewing
        from playwright.sync_api import sync_playwright
        from flask import make_response
        import tempfile
        import os
        
        # Convert logo to base64 for PDF
        logo_base64 = None
        try:
            logo_path = os.path.join(app.static_folder, 'img', 'logo.png')
            if os.path.exists(logo_path):
                import base64
                with open(logo_path, 'rb') as logo_file:
                    logo_data = logo_file.read()
                    logo_base64 = base64.b64encode(logo_data).decode('utf-8')
        except Exception as e:
            logger.warning(f"Could not load logo for PDF: {e}")
        
        # Render the same HTML template used for viewing
        html_content = render_template('salary_slip_view.html', 
                                     salary_slip=salary_slip,
                                     user=user,
                                     employee_details=employee_details,
                                     template=template,
                                     logo_base64=logo_base64,
                                     is_pdf=True)  # Flag to hide action buttons in PDF
        
        try:
            # Generate PDF using Playwright
            with sync_playwright() as p:
                browser = p.chromium.launch()
                page = browser.new_page()
                
                # Set content with base URL for static assets
                page.set_content(html_content, wait_until='networkidle')
                
                # Wait for all content to load
                page.wait_for_timeout(2000)
                
                # Generate PDF with proper formatting to capture full content
                pdf_data = page.pdf(
                    format='A4',
                    margin={
                        'top': '0.5in',
                        'right': '0.5in', 
                        'bottom': '0.5in',
                        'left': '0.5in'
                    },
                    print_background=True,
                    prefer_css_page_size=False,
                    display_header_footer=False,
                    scale=0.75,
                    width='8.27in',
                    height='11.7in'
                )
                
                browser.close()
                
        except Exception as e:
            logger.error(f"Error generating PDF with Playwright: {e}")
            flash('Error generating PDF. Please try again or use the print function.', 'error')
            return redirect(url_for('view_salary_slip', slip_id=slip_id))
        
        # Generate filename: EmployeeName_PayPeriod.pdf
        employee_name = user.name.replace(' ', '_') if user and user.name else 'Employee'
        pay_period = salary_slip.get_pay_period_string().replace(' ', '_')
        filename = f"{employee_name}_{pay_period}.pdf"
        
        # Create response
        response = make_response(pdf_data)
        response.headers['Content-Type'] = 'application/pdf'
        response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        return response
        
    except Exception as e:
        logger.error(f"Error generating PDF: {e}")
        flash('Error generating PDF. Please try again.', 'error')
        return redirect(url_for('view_salary_slip', slip_id=slip_id))
    finally:
        session.close()

# Projects
@app.route('/projects')
@login_required
def projects():
    session = get_db_session()
    try:
        projects = session.query(Project).order_by(Project.created_at.desc()).all()
        
        # Add enhanced project data
        for project in projects:
            project.created_by_name = project.get_created_by_name(session)
            project.project_manager_name = project.get_project_manager_name(session)
            project.task_stats = project.get_task_statistics()
            project.progress = project.calculate_progress(session)
        
        return render_template('projects.html', projects=projects)
    finally:
        session.close()

@app.route('/projects/add', methods=['GET', 'POST'])
@login_required
def add_project():
    if current_user.role not in ['admin', 'management']:
        flash('You do not have permission to create projects.', 'error')
        return redirect(url_for('projects'))
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            project = Project(
                name=request.form['name'],
                description=request.form.get('description'),
                start_date=datetime.strptime(request.form['start_date'], '%Y-%m-%d') if request.form.get('start_date') else None,
                end_date=datetime.strptime(request.form['end_date'], '%Y-%m-%d') if request.form.get('end_date') else None,
                priority=request.form.get('priority', 'medium'),
                budget=float(request.form['budget']) if request.form.get('budget') else None,
                created_by=current_user.discord_id or str(current_user.id),
                project_manager=request.form.get('project_manager') or current_user.discord_id or str(current_user.id),
                status='planning'
            )
            session.add(project)
            session.commit()
            
            # Add project creator as a member
            project_member = ProjectMember(
                project_id=project.id,
                user_id=current_user.discord_id or str(current_user.id),
                role='manager'
            )
            session.add(project_member)
            session.commit()
            
            flash('Project created successfully!', 'success')
            return redirect(url_for('projects'))
        except Exception as e:
            session.rollback()
            flash(f'Error creating project: {str(e)}', 'error')
        finally:
            session.close()
    
    # Get employees for project manager selection
    session = get_db_session()
    try:
        employees = session.query(User).filter_by(is_active=True).all()
        return render_template('add_project.html', employees=employees)
    finally:
        session.close()

@app.route('/projects/<int:project_id>/view')
@login_required
def view_project(project_id):
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            flash('Project not found.', 'error')
            return redirect(url_for('projects'))
        
        # Get project details
        project.created_by_name = project.get_created_by_name(session)
        project.project_manager_name = project.get_project_manager_name(session)
        project.task_stats = project.get_task_statistics()
        project.progress = project.calculate_progress(session)
        
        # Get project members
        members = session.query(ProjectMember).filter_by(project_id=project_id).all()
        for member in members:
            member.user_name = member.get_user_name(session)
        
        # Get project tasks
        tasks = session.query(Task).filter_by(project_id=project_id).order_by(Task.created_at.desc()).all()
        for task in tasks:
            task.assigned_to_name = task.get_assigned_to_name(session)
            task.created_by_name = task.get_created_by_name(session)
        
        return render_template('view_project.html', project=project, members=members, tasks=tasks)
    finally:
        session.close()

@app.route('/api/projects', methods=['GET'])
@login_required
def api_projects():
    session = get_db_session()
    try:
        projects = session.query(Project).all()
        project_list = []
        for project in projects:
            project_list.append({
                'id': project.id,
                'name': project.name,
                'description': project.description,
                'status': project.status,
                'priority': project.priority,
                'progress_percentage': project.progress_percentage,
                'start_date': project.start_date.isoformat() if project.start_date else None,
                'end_date': project.end_date.isoformat() if project.end_date else None,
                'created_by': project.created_by,
                'project_manager': project.project_manager
            })
        return jsonify(project_list)
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/status', methods=['POST'])
@login_required
def update_project_status(project_id):
    if current_user.role not in ['admin', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    new_status = data.get('status')
    
    if not new_status or new_status not in ['planning', 'active', 'on_hold', 'completed', 'cancelled']:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400
    
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        project.status = new_status
        project.updated_at = get_ist_now()
        session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

# API endpoints for Discord bot integration
@app.route('/api/tasks', methods=['GET'])
@login_required
def api_tasks():
    session = get_db_session()
    try:
        tasks = session.query(Task).all()
        task_list = []
        for task in tasks:
            task_list.append({
                'id': task.id,
                'title': task.title,
                'description': task.description,
                'status': task.status,
                'assigned_to': task.assigned_to,
                'deadline': task.deadline.isoformat() if task.deadline else None,
                'priority': task.priority,
                'points': task.points
            })
        return jsonify(task_list)
    finally:
        session.close()

@app.route('/api/tasks/<int:task_id>/assign', methods=['POST'])
@login_required
def assign_task(task_id):
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    assigned_to = data.get('assigned_to')
    
    if not assigned_to:
        return jsonify({'success': False, 'error': 'User ID required'}), 400
    
    session = get_db_session()
    try:
        task = session.query(Task).filter_by(id=task_id).first()
        if not task:
            return jsonify({'success': False, 'error': 'Task not found'}), 404
        
        # Verify user exists
        user = session.query(User).filter_by(discord_id=assigned_to).first()
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        task.assigned_to = assigned_to
        task.status = 'pending'  # Set to pending when assigned
        session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/tasks/<int:task_id>/status', methods=['POST'])
@login_required
def update_task_status(task_id):
    data = request.get_json()
    new_status = data.get('status')
    
    if not new_status or new_status not in ['pending', 'in_progress', 'completed']:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400
    
    session = get_db_session()
    try:
        task = session.query(Task).filter_by(id=task_id).first()
        if not task:
            return jsonify({'success': False, 'error': 'Task not found'}), 404
        
        # Check authorization: admin/hr/management or task assignee
        is_authorized = current_user.role in ['admin', 'hr', 'management']
        is_assigned = task.assigned_to == current_user.discord_id
        
        if not is_authorized and not is_assigned:
            return jsonify({'success': False, 'error': 'Unauthorized'}), 403
        
        task.status = new_status
        task.updated_at = get_ist_now()
        session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
@login_required
def delete_task(task_id):
    if current_user.role not in ['admin', 'hr', 'management']:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        task = session.query(Task).filter_by(id=task_id).first()
        if not task:
            return jsonify({'success': False, 'error': 'Task not found'}), 404
        
        session.delete(task)
        session.commit()
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/approve', methods=['POST'])
@login_required
def approve_leave(leave_id):
    logger.info(f"Approve leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
    if current_user.role not in ['admin', 'hr', 'management']:
        logger.warning(f"Unauthorized approve attempt by user {current_user.id} with role {current_user.role}")
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        leave_request = session.query(LeaveRequest).filter_by(id=leave_id).first()
        if not leave_request:
            logger.warning(f"Leave request {leave_id} not found")
            return jsonify({'success': False, 'error': 'Leave request not found'}), 404
        
        logger.info(f"Found leave request {leave_id}: user={leave_request.user_id}, status={leave_request.status}")
        
        leave_request.status = 'approved'
        leave_request.approved_by = current_user.discord_id or str(current_user.id)
        leave_request.updated_at = get_ist_now()
        session.commit()
        logger.info(f"Leave request {leave_id} approved successfully")
        
        # User stats update removed - previously updated user statistics
        logger.info(f"User stats would have been updated for user {leave_request.user_id}")
        
        # Activity logging removed - previously logged leave approval activity
        logger.info(f"Activity would have been logged for leave approval {leave_id}")
        
        # Send Discord notification
        try:
            send_leave_status_notification(
                leave_request.user_id,
                'Leave Request',
                'approved',
                leave_request.start_date.strftime('%B %d, %Y'),
                leave_request.end_date.strftime('%B %d, %Y')
            )
            logger.info(f"Discord notification sent for leave approval {leave_id}")
        except Exception as e:
            logger.warning(f"Failed to send Discord notification: {e}")
        
        return jsonify({'success': True, 'message': 'Leave request approved successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error approving leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to approve leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/reject', methods=['POST'])
@login_required
def reject_leave(leave_id):
    logger.info(f"Reject leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
    if current_user.role not in ['admin', 'hr', 'management']:
        logger.warning(f"Unauthorized reject attempt by user {current_user.id} with role {current_user.role}")
        return jsonify({'success': False, 'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        if not data:
            logger.warning(f"No JSON data received for reject request {leave_id}")
            return jsonify({'success': False, 'error': 'No data provided'}), 400
        
        rejection_reason = data.get('reason', 'No reason provided')
        logger.info(f"Rejection reason: {rejection_reason}")
    except Exception as json_error:
        logger.error(f"Error parsing JSON data: {json_error}")
        return jsonify({'success': False, 'error': 'Invalid JSON data'}), 400
    
    session = get_db_session()
    try:
        leave_request = session.query(LeaveRequest).filter_by(id=leave_id).first()
        if not leave_request:
            logger.warning(f"Leave request {leave_id} not found")
            return jsonify({'success': False, 'error': 'Leave request not found'}), 404
        
        logger.info(f"Found leave request {leave_id}: user={leave_request.user_id}, status={leave_request.status}")
        
        leave_request.status = 'rejected'
        leave_request.approved_by = current_user.discord_id or str(current_user.id)
        leave_request.rejection_reason = rejection_reason
        leave_request.updated_at = get_ist_now()
        session.commit()
        logger.info(f"Leave request {leave_id} rejected successfully")
        
        # User stats update removed - previously updated user statistics
        logger.info(f"User stats would have been updated for user {leave_request.user_id}")
        
        # Activity logging removed - previously logged leave rejection activity
        logger.info(f"Activity would have been logged for leave rejection {leave_id}")
        
        # Send Discord notification
        try:
            send_leave_status_notification(
                leave_request.user_id,
                'Leave Request',
                'rejected',
                leave_request.start_date.strftime('%B %d, %Y'),
                leave_request.end_date.strftime('%B %d, %Y'),
                rejection_reason
            )
            logger.info(f"Discord notification sent for leave rejection {leave_id}")
        except Exception as e:
            logger.warning(f"Failed to send Discord notification: {e}")
        
        return jsonify({'success': True, 'message': 'Leave request rejected successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error rejecting leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to reject leave: {str(e)}'}), 500
    finally:
        session.close()

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000) 
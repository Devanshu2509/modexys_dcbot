from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_from_directory, make_response
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from markupsafe import Markup, escape
from werkzeug.security import  check_password_hash
from datetime import datetime, timedelta, date
import os
from dotenv import load_dotenv
from models.database import (get_db_session, Task, LeaveRequest, Attendance, Project, ProjectMember, UserPoints, Reward, Payroll, get_user_display_name,  User, EmployeeSalaryDetails, SalarySlip, SalarySlipTemplate, get_or_create_employee_salary_details, number_to_words, UserLeaveBalance, get_or_create_user_leave_balance, get_suggested_carry_forward, update_leave_balance_on_request, update_leave_balance_on_approval, update_leave_balance_on_rejection, SocialActivity, SocialActivityLog,  get_user_social_stats, initialize_default_social_activities, WebNotification, NotificationPreference, create_web_notification, get_or_create_notification_preferences, get_user_notifications, mark_notification_as_read, dismiss_notification, get_unread_notification_count, notify_task_assigned, notify_leave_status, notify_reward_redeemed, notify_social_activity, notify_system_message,JobOpening, JobApplication,Interview,SystemAuditLog, LoginLog, create_audit_log, create_login_log, create_smart_audit_log,cleanup_old_audit_logs, get_audit_log_stats,BugReport, BugComment, BugAttachment, create_bug_report, create_bug_comment, update_bug_status,assign_bug, get_bug_statistics, get_bug_statistics_for_user, notify_bug_assignment, notify_bug_status_change, Holiday, Visitor, Meeting, WFHRequest, ZKTecoPunchLog, get_department_names)
from role_management import determine_user_role, can_access_hr_features, can_access_admin_panel
from utils.timezone import get_ist_now,format_ist_time
from utils.discord_messaging import send_leave_status_notification, send_task_assignment_notification
from utils.permission_manager import require_permission, permission_manager
import json
import logging  
import threading
import time
from typing import Optional, Dict, List, Tuple
# Discord OAuth imports
from authlib.integrations.flask_client import OAuth
import requests
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, Date, Index, func, or_, and_, case

load_dotenv()

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'your-secret-key-change-in-production')

# Initialize CSRF protection
csrf = CSRFProtect(app)

# Template filters
@app.template_filter('nl2br')
def nl2br_filter(text):
    """Convert newlines to HTML line breaks"""
    if not text:
        return text
    try:
        # Normalize existing HTML br tags to newlines, then escape and re-insert <br>
        normalized = str(text).replace('\r\n', '\n')
        normalized = normalized.replace('<br />', '\n').replace('<br/>', '\n').replace('<br>', '\n')
        escaped = escape(normalized)
        return Markup(str(escaped).replace('\n', '<br>'))
    except Exception:
        # Fallback to simple replace if anything unexpected occurs
        return Markup(escape(str(text)).replace('\n', '<br>'))

# Discord OAuth Configuration
app.config['DISCORD_CLIENT_ID'] = os.getenv('DISCORD_CLIENT_ID')
app.config['DISCORD_CLIENT_SECRET'] = os.getenv('DISCORD_CLIENT_SECRET')
app.config['DISCORD_REDIRECT_URI'] = os.getenv('DISCORD_REDIRECT_URI', '')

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

# Make CSRF token available in templates
@app.template_global()
def csrf_token():
    """Template function to get CSRF token"""
    from flask_wtf.csrf import generate_csrf
    return generate_csrf()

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
        
        redirect_uri = app.config['DISCORD_REDIRECT_URI']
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
                    real_name=display_name,  
                    email=email,
                    password_hash='DISCORD_OAUTH_USER',  # Dummy value for OAuth users
                    role=user_role,  
                    avatar_url=avatar_url, 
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
                user.avatar_url = avatar_url 
                if email and not user.email:
                    user.email = email
                db_session.commit()
                print("Updated existing Discord user")
                flash(f'Welcome back, {display_name}!', 'success')
            
            if user.is_active:
                print("User is active, logging in...")
                remember_me = session.pop('remember_me', False)
                
                create_login_log(
                    session=db_session,
                    user_id=user.discord_id,
                    login_type='discord',
                    success=True,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    session_id=session.get('session_id')
                )
                
                login_user(user, remember=remember_me)
                print(f"Login successful (remember={remember_me}), redirecting to dashboard")
                return redirect(url_for('dashboard'))
            else:
                print("User is not active")
                
                # Log failed login (account disabled)
                create_login_log(
                    session=db_session,
                    user_id=user.discord_id,
                    login_type='discord',
                    success=False,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    failure_reason='Account disabled'
                )
                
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
        
        # Log authentication failure
        try:
            failure_session = get_db_session()
            try:
                create_login_log(
                    session=failure_session,
                    user_id=None,  
                    login_type='discord',
                    success=False,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    failure_reason=f'OAuth error: {str(e)}'
                )
            finally:
                failure_session.close()
        except Exception as log_error:
            print(f"Failed to log authentication failure: {log_error}")
        
        # Handle rate limiting specifically
        if "rate limited" in str(e).lower():
            flash('Discord authentication is temporarily rate limited. Please wait a few minutes and try again.', 'warning')
        else:
            flash(f'Authentication failed: {str(e)}', 'error')
        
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
                # Log successful login
                create_login_log(
                    session=db_session,
                    user_id=user.discord_id or str(user.id),
                    login_type='web',
                    success=True,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    session_id=session.get('session_id')
                )
                
                login_user(user, remember=remember_me)
                flash(f'Logged in successfully!{"  You will be remembered for 30 days." if remember_me else ""}', 'success')
                next_page = request.args.get('next')
                return redirect(next_page) if next_page else redirect(url_for('dashboard'))
            else:
                # Log failed login attempt
                failure_reason = 'Invalid credentials'
                if user and not user.is_active:
                    failure_reason = 'Account disabled'
                elif not user:
                    failure_reason = 'User not found'
                
                create_login_log(
                    session=db_session,
                    user_id=user.discord_id or str(user.id) if user else None,
                    login_type='web',
                    success=False,
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    failure_reason=failure_reason
                )
                
                flash('Invalid email or password', 'error')
        finally:
            db_session.close()
    
    return render_template('fallback_login.html')

@app.route('/logout')
@login_required
def logout():
    # Log the logout before actually logging out (to capture user info)
    try:
        logout_session = get_db_session()
        try:
            # Create logout log entry
            create_audit_log(
                session=logout_session,
                user_id=current_user.discord_id or str(current_user.id),
                action_type='logout',
                resource_type='user',
                resource_id=current_user.discord_id or str(current_user.id),
                changes_summary=f"User logged out: {current_user.name}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent'),
                request_method=request.method,
                request_url=request.url,
                platform='web'
            )
        finally:
            logout_session.close()
    except Exception as e:
        print(f"Failed to log logout: {e}")
    
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/profile')
@login_required
def profile():
    """Enhanced user profile page with gamification features"""
    session = get_db_session()
    try:
        # Calculate simple statistics directly
        if current_user.discord_id:
            user_id = current_user.discord_id or str(current_user.id)
            active_tasks = session.query(Task).filter_by(assigned_to=user_id, status='in_progress').count()
            completed_tasks = session.query(Task).filter_by(assigned_to=user_id, status='completed').count()
            
            leave_balance = get_or_create_user_leave_balance(session, user_id)
            
            total_attendance = session.query(Attendance).filter_by(user_id=user_id).count()
            attendance_rate = min(95, max(75, 85 + (total_attendance * 2)))  
            
            # Calculate total leave statistics
            total_allocated = (leave_balance.earned_leaves_allocated + 
                              leave_balance.casual_leaves_allocated + 
                              leave_balance.sick_leaves_allocated)
            total_used = (leave_balance.earned_leaves_used + 
                         leave_balance.casual_leaves_used + 
                         leave_balance.sick_leaves_used)
            total_pending = (leave_balance.earned_leaves_pending + 
                            leave_balance.casual_leaves_pending + 
                            leave_balance.sick_leaves_pending)
            total_remaining = (leave_balance.earned_leaves_remaining + 
                              leave_balance.casual_leaves_remaining + 
                              leave_balance.sick_leaves_remaining)
            
            stats = {
                'active_tasks': active_tasks,
                'completed_tasks': completed_tasks,
                'leave_days_used': total_used,
                'leave_days_total': total_allocated,
                'leave_days_pending': total_pending,
                'leave_days_remaining': total_remaining,
                'attendance_rate': attendance_rate,
                # Individual leave types
                'earned_leave_remaining': leave_balance.earned_leaves_remaining,
                'earned_leave_total': leave_balance.earned_leaves_allocated + leave_balance.earned_leaves_carried_forward,
                'casual_leave_remaining': leave_balance.casual_leaves_remaining,
                'casual_leave_total': leave_balance.casual_leaves_allocated,
                'sick_leave_remaining': leave_balance.sick_leaves_remaining,
                'sick_leave_total': leave_balance.sick_leaves_allocated,
                'comp_off_remaining': leave_balance.comp_off_remaining,
                'comp_off_total': leave_balance.comp_off_available
            }
            
            # Get user points and gamification data
            user_points_data = session.query(UserPoints).filter_by(user_id=user_id).first()
            user_points = None
            if user_points_data:
                # Calculate level and progress
                level = (user_points_data.points // 100) + 1
                points_in_level = user_points_data.points % 100
                points_to_next = 100 - points_in_level
                level_progress = (points_in_level / 100) * 100
                
                # Get user rank
                rank = session.query(UserPoints).filter(
                    UserPoints.points > user_points_data.points
                ).count() + 1
                
                # Create level badge
                if level >= 20:
                    level_badge = "👑 Legendary"
                elif level >= 15:
                    level_badge = "💎 Diamond"
                elif level >= 10:
                    level_badge = "🔥 Master"
                elif level >= 7:
                    level_badge = "⭐ Expert"
                elif level >= 5:
                    level_badge = "🚀 Advanced"
                elif level >= 3:
                    level_badge = "🌟 Intermediate"
                else:
                    level_badge = "🌱 Beginner"
                
                user_points = {
                    'points': user_points_data.points,
                    'level': level,
                    'level_badge': level_badge,
                    'points_to_next': points_to_next,
                    'level_progress': level_progress,
                    'rank': rank
                }
            
            # Get available rewards
            available_rewards = session.query(Reward).filter_by(is_active=True).order_by(Reward.points_required).all()
            
            # Calculate years of service
            years_of_service = 0
            if current_user.join_date:
                from datetime import datetime
                years_of_service = (datetime.now().date() - current_user.join_date).days // 365
            
            # Get achievements (based on level and points)
            achievements = []
            if user_points and user_points['points'] >= 100:
                achievements.append({
                    'name': 'First Century',
                    'description': 'Earned your first 100 points',
                    'emoji': '💯'
                })
            if user_points and user_points['level'] >= 5:
                achievements.append({
                    'name': 'Level Master',
                    'description': 'Reached level 5',
                    'emoji': '🚀'
                })
            if user_points and user_points['points'] >= 500:
                achievements.append({
                    'name': 'High Achiever',
                    'description': 'Earned 500+ points',
                    'emoji': '🏆'
                })
            if completed_tasks >= 10:
                achievements.append({
                    'name': 'Task Master',
                    'description': 'Completed 10+ tasks',
                    'emoji': '✅'
                })
            
            total_users = session.query(UserPoints).count()
            
            from datetime import datetime as dt
            
            activities = [
                {
                    'activity_type': 'task_completed',
                    'activity_description': f'Completed {completed_tasks} tasks',
                    'created_at': dt.now()
                }
            ] if completed_tasks > 0 else []
            
        else:
            stats = {'active_tasks': 0, 'completed_tasks': 0, 'leave_days_used': 0, 'leave_days_total': 24, 'attendance_rate': 0}
            user_points = None
            available_rewards = []
            years_of_service = 0
            achievements = []
            total_users = 0
            activities = []
        
        return render_template('profile.html', 
                             user_stats=stats,
                             recent_activities=activities,
                             user_points=user_points,
                             available_rewards=available_rewards,
                             years_of_service=years_of_service,
                             achievements=achievements,
                             total_users=total_users)
    finally:
        session.close()

# Dashboard routes
@app.route('/dashboard')
@login_required
@require_permission('dashboard')
def dashboard():
    session = get_db_session()
    try:
        stats = {}
        
        if current_user.role in ['admin', 'hr', 'management']:
            stats['total_employees'] = session.query(User).filter_by(is_active=True).count()
            stats['pending_leaves'] = session.query(LeaveRequest).filter_by(status='pending').count()
            stats['active_tasks'] = session.query(Task).filter(Task.status.in_(['pending', 'in_progress'])).count()
            stats['total_projects'] = session.query(Project).count()
            stats['active_employees'] = session.query(User).filter_by(is_active=True).count()
            stats['urgent_leaves'] = session.query(LeaveRequest).filter_by(status='pending').count()
            stats['overdue_tasks'] = session.query(Task).filter(Task.deadline < datetime.now(), Task.status.in_(['pending', 'in_progress'])).count()
        
        user_tasks = []
        user_leaves = []
        
        if current_user.discord_id:
            user_tasks = session.query(Task).filter_by(assigned_to=current_user.discord_id).limit(5).all()
            user_leaves = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id).order_by(LeaveRequest.created_at.desc()).limit(5).all()
        
        # Get user task statistics
        user_task_stats = {
            'total': 0,
            'pending': 0,
            'in_progress': 0,
            'completed': 0,
            'overdue': 0
        }
        
        if current_user.discord_id:
            user_task_stats['total'] = session.query(Task).filter_by(assigned_to=current_user.discord_id).count()
            user_task_stats['pending'] = session.query(Task).filter_by(assigned_to=current_user.discord_id, status='pending').count()
            user_task_stats['in_progress'] = session.query(Task).filter_by(assigned_to=current_user.discord_id, status='in_progress').count()
            user_task_stats['completed'] = session.query(Task).filter_by(assigned_to=current_user.discord_id, status='completed').count()
            user_task_stats['overdue'] = session.query(Task).filter(
                Task.assigned_to == current_user.discord_id,
                Task.deadline < datetime.now(),
                Task.status.in_(['pending', 'in_progress'])
            ).count()
        
        # Get attendance statistics
        attendance_stats = {
            'days_present': 0,
            'this_month': 0,
            'total_days': 0,
            'percentage': 0
        }
        
        if current_user.discord_id:
            current_month = date.today().month
            current_year = date.today().year
            
            # Count attendance for current month
            attendance_count = session.query(Attendance).filter(
                Attendance.user_id == current_user.discord_id,
                Attendance.date.between(
                    date(current_year, current_month, 1),
                    date.today()
                )
            ).count()
            
            # Calculate working days in current month up to today
            import calendar
            working_days = len([d for d in range(1, date.today().day + 1) 
                              if date(current_year, current_month, d).weekday() < 5])
            
            attendance_stats['days_present'] = attendance_count
            attendance_stats['this_month'] = attendance_count
            attendance_stats['total_days'] = working_days
            attendance_stats['percentage'] = round((attendance_count / working_days * 100) if working_days > 0 else 0)
        
        leave_balance = {
            'annual_leave': 21,  
            'sick_leave': 0,  
            'used_annual': 0,
            'used_sick': 0,
            'remaining_annual': 21,
            'remaining_sick': 0,
            'total': 21,
            'used': 0,
            'remaining': 21
        }
        
        if current_user.discord_id:
            current_year = date.today().year
            user_balance = get_or_create_user_leave_balance(session, current_user.discord_id, current_year)
            
            # Update leave balance with new MODEXYS policy structure
            leave_balance['earned_leave'] = ((user_balance.earned_leaves_allocated  or 0 )+ (user_balance.earned_leaves_carried_forward or 0 ))
            leave_balance['used_earned'] = user_balance.earned_leaves_used
            leave_balance['remaining_earned'] = user_balance.earned_leaves_remaining
            leave_balance['carried_forward'] = user_balance.earned_leaves_carried_forward
            
            leave_balance['casual_leave'] = user_balance.casual_leaves_allocated
            leave_balance['used_casual'] = user_balance.casual_leaves_used
            leave_balance['remaining_casual'] = user_balance.casual_leaves_remaining
            
            leave_balance['sick_leave'] = user_balance.sick_leaves_allocated
            leave_balance['used_sick'] = user_balance.sick_leaves_used
            leave_balance['remaining_sick'] = user_balance.sick_leaves_remaining
            
            leave_balance['comp_off_available'] = user_balance.comp_off_available
            leave_balance['comp_off_used'] = user_balance.comp_off_used
            leave_balance['comp_off_remaining'] = user_balance.comp_off_remaining
            
            leave_balance['lwp_used'] = user_balance.lwp_days_used
            
            # Total paid leaves
            leave_balance['total_paid_remaining'] = user_balance.total_paid_leaves_remaining
            leave_balance['probation_completed'] = current_user.probation_completed
        
        # Get reward points
        reward_points = {
            'total': 0,
            'earned_today': 0,
            'next_milestone': 100
        }
        
        if current_user.discord_id:
            user_points = session.query(UserPoints).filter_by(user_id=current_user.discord_id).first()
            if user_points:
                reward_points['total'] = user_points.points
                
                today_start = datetime.combine(date.today(), datetime.min.time())
                today_activity = session.query(SocialActivityLog).filter(
                    SocialActivityLog.sender_id == current_user.discord_id,
                    SocialActivityLog.created_at >= today_start
                ).all()
                
                today_points = sum(activity.points_spent for activity in today_activity if activity.points_spent)
                reward_points['earned_today'] = today_points
                
                current_points = user_points.points
                milestones = [100, 250, 500, 1000, 2500, 5000, 10000]
                next_milestone = milestones[-1]  
                
                for milestone in milestones:
                    if current_points < milestone:
                        next_milestone = milestone
                        break
                
                reward_points['next_milestone'] = next_milestone
        
        # Get upcoming deadlines
        upcoming_deadlines = []
        if current_user.discord_id:
            upcoming_tasks = session.query(Task).filter(
                Task.assigned_to == current_user.discord_id,
                Task.deadline.isnot(None),
                Task.status.in_(['pending', 'in_progress']),
                Task.deadline > datetime.now()
            ).order_by(Task.deadline.asc()).limit(5).all()
            
            for task in upcoming_tasks:
                if task.deadline:
                    time_left = task.deadline - datetime.now()
                    days_left = time_left.days
                    
                    # Get project name
                    project_name = task.project.name if task.project else 'No Project'
                    
                    # Create deadline object with all required fields
                    deadline = type('Deadline', (), {
                        'task_title': task.title,
                        'project_name': project_name,
                        'deadline_date': task.deadline,
                        'days_left': days_left,
                        'is_overdue': task.deadline < datetime.now()
                    })()
                    
                    upcoming_deadlines.append(deadline)
        
        recent_notifications = []
        if current_user.discord_id:
            notifications = session.query(WebNotification).filter_by(
                user_id=current_user.discord_id
            ).order_by(WebNotification.created_at.desc()).limit(5).all()
            
            recent_notifications = notifications
        
        # Check if user can use check-in/checkout functionality
        can_checkin_checkout = False
        if current_user.discord_id:
            from models.database import can_user_checkin_checkout
            can_checkin_checkout = can_user_checkin_checkout(session, current_user.discord_id)
        
        return render_template('dashboard.html', 
                             stats=stats, 
                             user_tasks=user_tasks, 
                             user_leaves=user_leaves,
                             user_task_stats=user_task_stats,
                             attendance_stats=attendance_stats,
                             leave_balance=leave_balance,
                             reward_points=reward_points,
                             upcoming_deadlines=upcoming_deadlines,
                             recent_notifications=recent_notifications,
                             can_checkin_checkout=can_checkin_checkout)
    finally:
        session.close()

@app.route('/employees')
@login_required
@require_permission('employees')
def employees():
    
    session = get_db_session()
    try:
        # Get all users (both active and inactive for admin and HR)
        if current_user.role in ['admin','hr','management']:
            employees = session.query(User).all()  # Admin, HR, and management see all users
        else:
            employees = session.query(User).filter_by(is_active=True).all()  # Others see only active
        
    
        employees = sorted(employees, key=lambda x: (not x.is_active, x.name.lower()))
        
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
@require_permission('employees.add')
def add_employee():
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Check if user already exists by email, Discord ID, or Employee ID
            email = request.form.get('email')
            discord_id = request.form.get('discord_id')
            employee_id = request.form.get('employee_id')
            
            existing_user = None
            if email:
                existing_user = session.query(User).filter_by(email=email).first()
            if not existing_user and discord_id:
                existing_user = session.query(User).filter_by(discord_id=discord_id).first()
            if not existing_user and employee_id:
                existing_user = session.query(User).filter_by(employee_id=employee_id).first()
            
            if existing_user:
                if existing_user.email == email:
                    flash('Employee with this email already exists.', 'error')
                elif existing_user.discord_id == discord_id:
                    flash('Employee with this Discord ID already exists.', 'error')
                elif existing_user.employee_id == employee_id:
                    flash('Employee with this Employee ID already exists. Please use a unique Employee ID.', 'error')
                return render_template('add_employee.html')
            
            employee = User(
                discord_id=discord_id if discord_id and discord_id.strip() else None,
                discord_username=request.form.get('discord_username', ''),
                name=request.form['name'],
                real_name=request.form['name'],
                email=email,
                password_hash='DISCORD_OAUTH_USER',  
                role=request.form.get('role', 'employee'),
                department=request.form.get('department'),
                employee_id=employee_id,  
                join_date=datetime.strptime(request.form['join_date'], '%Y-%m-%d').date() if request.form.get('join_date') else None,
                birth_date=datetime.strptime(request.form['birth_date'], '%Y-%m-%d').date() if request.form.get('birth_date') else None,
                salary=float(request.form['salary']) if request.form.get('salary') else None,
                previous_organisation=request.form.get('previous_organisation'),
                background_verification_status=request.form.get('background_verification_status'),
                is_active=True
            )
            session.add(employee)
            session.commit()
            
            create_smart_audit_log(
                session=session,
                user_id=current_user.discord_id or str(current_user.id),
                action_type='create',
                resource_type='employee',
                resource_id=str(employee.id),
                changes_summary=f"Created new employee: {employee.name} (Role: {employee.role}, Department: {employee.department or 'N/A'})",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent', 'Unknown')
            )
            
            if discord_id:
                try:
                    from utils.discord_messaging import send_general_notification
                    
                    welcome_message = f"""Welcome to the team, **{employee.name}**! 🎉

Your account has been set up in our HR Portal system. You now have access to:

• 📋 **Task Management** - View and manage your assigned tasks
• 📅 **Leave Requests** - Submit and track your leave applications  
• ⏰ **Attendance Tracking** - Check in/out and view your attendance
• 🎮 **Gamification System** - Earn points and redeem rewards
• 💰 **Payroll & Salary Slips** - Access your salary information

**Getting Started:**
• Visit our HR Portal at the web interface
• Use Discord commands like `/points`, `/tasks`, `/leaves`
• Check out `/help` for all available commands

We're excited to have you on board! If you have any questions, feel free to reach out to HR or your manager."""
                    
                    send_general_notification(
                        discord_id,
                        f'Welcome to {employee.department or "the Company"}! 🎉',
                        welcome_message,
                        'welcome'
                    )
                    
                except Exception as e:
                    logger.warning(f"Failed to send welcome Discord notification: {e}")
            
            try:
                admin_users = session.query(User).filter(
                    User.role.in_(['admin', 'hr']),
                    User.is_active == True
                ).all()
                
                for admin_user in admin_users:
                    # Skip if admin added themselves
                    if admin_user.id != current_user.id:
                        create_web_notification(
                            session=session,
                            user_id=admin_user.discord_id,
                            title=f"New Employee Added: {employee.name}",
                            message=f"New employee '{employee.name}' has been added to {employee.department or 'the company'} by {current_user.name}. Role: {employee.role.title()}",
                            notification_type='employee',
                            priority='normal',
                            icon='👤',
                            color='blue',
                            action_url='/employees',
                            action_text='View Employees',
                            related_id=str(employee.id)
                        )
                        
                        # Send Discord notification to admin
                        try:
                            from utils.discord_messaging import send_discord_notification
                            
                            message_data = {
                                'title': '👤 New Employee Added',
                                'description': f'A new employee has been added to the system.',
                                'fields': [
                                    {'name': '👤 Employee', 'value': employee.name, 'inline': True},
                                    {'name': '🏢 Department', 'value': employee.department or 'Not specified', 'inline': True},
                                    {'name': '📋 Role', 'value': employee.role.title(), 'inline': True},
                                    {'name': '👨‍💼 Added By', 'value': current_user.name, 'inline': True},
                                    {'name': '📅 Join Date', 'value': employee.join_date.strftime('%B %d, %Y') if employee.join_date else 'Not specified', 'inline': True},
                                    {'name': '💰 Salary', 'value': f'₹{employee.salary:,.2f}' if employee.salary else 'Not specified', 'inline': True}
                                ],
                                'color': 0x2ECC71,  # Green
                                'footer': 'HR Portal • Employee Management'
                            }
                            
                            send_discord_notification(
                                admin_user.discord_id,
                                'employee_added',
                                '👤 New Employee Added',
                                f'{employee.name} joined the team',
                                message_data,
                                'normal'
                            )
                        except Exception as e:
                            logger.warning(f"Failed to send Discord notification to admin {admin_user.discord_id}: {e}")
                            
                logger.info(f"Created admin notifications for {len(admin_users)} admins about new employee {employee.name}")
            except Exception as e:
                logger.warning(f"Failed to create admin notifications for new employee: {e}")
            
            flash('Employee added successfully!', 'success')
            return redirect(url_for('employees'))
        except Exception as e:
            session.rollback()
            flash(f'Error adding employee: {str(e)}', 'error')
        finally:
            session.close()
    
    # Generate suggested employee ID for GET request
    session_temp = get_db_session()
    try:
        # Get the highest existing employee ID with MM prefix
        last_employee = session_temp.query(User).filter(
            User.employee_id.like('MM%')
        ).order_by(User.employee_id.desc()).first()
        
        if last_employee and last_employee.employee_id:
            # Extract number from last employee ID (e.g., MM003 -> 3)
            try:
                last_number = int(last_employee.employee_id[2:])
                suggested_id = f"MM{last_number + 1:03d}"
            except ValueError:
                # If last employee ID doesn't follow MMxxx format, start from MM001
                suggested_id = "MM001"
        else:
            suggested_id = "MM001"
    except Exception:
        suggested_id = "MM001"
    finally:
        session_temp.close()
    
    # Get active departments for the dropdown
    departments = get_department_names(session_temp)
    
    return render_template('add_employee.html', suggested_employee_id=suggested_id, departments=departments)

@app.route('/api/check-employee-id', methods=['POST'])
@login_required
@require_permission('employees.check_id')
def check_employee_id():
    """Check if employee ID is unique"""
    employee_id = request.json.get('employee_id', '').strip()
    exclude_user_id = request.json.get('exclude_user_id')  # For edit mode
    
    if not employee_id:
        return jsonify({'available': False, 'message': 'Employee ID is required'})
    
    session = get_db_session()
    try:
        query = session.query(User).filter(User.employee_id == employee_id)
        if exclude_user_id:
            query = query.filter(User.id != exclude_user_id)
        
        existing_employee = query.first()
        
        if existing_employee:
            return jsonify({
                'available': False, 
                'message': f'Employee ID {employee_id} is already in use by {existing_employee.name}'
            })
        else:
            return jsonify({
                'available': True, 
                'message': f'Employee ID {employee_id} is available'
            })
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        session.close()

@app.route('/employees/bulk-upload', methods=['GET', 'POST'])
@login_required
@require_permission('employees.bulk_upload')
def bulk_upload_employees():
    """Bulk upload employees from Excel file"""
    
    if request.method == 'POST':
        if 'excel_file' not in request.files:
            flash('No file uploaded.', 'error')
            return redirect(request.url)
        
        file = request.files['excel_file']
        if file.filename == '':
            flash('No file selected.', 'error')
            return redirect(request.url)
        
        if not file.filename.lower().endswith(('.xlsx', '.xls')):
            flash('Please upload an Excel file (.xlsx or .xls).', 'error')
            return redirect(request.url)
        
        try:
            import openpyxl
            from io import BytesIO
            import uuid
            
            # Read Excel file
            file_content = file.read()
            workbook = openpyxl.load_workbook(BytesIO(file_content))
            sheet = workbook.active
            
            # Validate headers
            expected_headers = [
                'Employee ID', 'Full Name', 'Email', 'Phone Number', 'Department', 
                'Designation', 'Role', 'Employee Type', 'Reporting Manager', 'Joining Date', 'Birth Date',
                'Gender', 'Marital Status', 'Nationality', 'Blood Group',
                'Current Address Line 1', 'Current Address Line 2', 'Current City',
                'Current State', 'Current Country', 'Current Postal Code',
                'Permanent Address Line 1', 'Permanent Address Line 2', 'Permanent City',
                'Permanent State', 'Permanent Country', 'Permanent Postal Code',
                'Same As Current Address', 'Bank Name', 'Bank Account Number',
                'Account Holder Name', 'IFSC Code', 'Branch Name', 'Aadhar Number',
                'PAN Number', 'Passport Number', 'Voter ID',
                'Emergency Contact Name', 'Emergency Contact Phone', 'Emergency Contact Relation',
                'Highest Qualification', 'University/College', 'Graduation Year',
                'Specialization', 'Previous Experience (Years)', 'Previous Organisation', 'Background Verification Status', 'Skills', 'Certifications',
                'Work Location', 'Probation Period (Months)', 'Confirmation Date',
                'Salary', 'Medical Conditions', 'Discord ID'
            ]
            
            # Get headers from first row
            headers = []
            for cell in sheet[1]:
                headers.append(cell.value if cell.value else '')
            
            # Check if required headers are present
            required_headers = ['Employee ID', 'Full Name', 'Email', 'Department', 'Role']
            missing_headers = [h for h in required_headers if h not in headers]
            if missing_headers:
                flash(f'Missing required columns: {", ".join(missing_headers)}', 'error')
                return redirect(request.url)
            
            session = get_db_session()
            try:
                employees_added = []
                employees_failed = []
                
                # Process each row (skip header)
                for row_num, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
                    if not any(row):  # Skip empty rows
                        continue
                    
                    # Create dictionary from row data
                    row_data = {}
                    for i, header in enumerate(headers):
                        if i < len(row):
                            row_data[header] = row[i]
                    
                    try:
                        # Validate required fields
                        employee_id = str(row_data.get('Employee ID', '')).strip()
                        full_name = str(row_data.get('Full Name', '')).strip()
                        email = str(row_data.get('Email', '')).strip()
                        department = str(row_data.get('Department', '')).strip()
                        role = str(row_data.get('Role', '')).strip().lower()
                        
                        if not all([employee_id, full_name, email, department, role]):
                            employees_failed.append(f'Row {row_num}: Missing required fields')
                            continue
                        
                        # Validate role
                        valid_roles = ['employee', 'developer', 'designer', 'tester', 'content_writer', 'hr', 'management', 'admin']
                        if role not in valid_roles:
                            employees_failed.append(f'Row {row_num}: Invalid role "{role}"')
                            continue
                        
                        # Validate department - get from database
                        from models.database import get_department_names
                        valid_departments = get_department_names(session)
                        if valid_departments and department not in valid_departments:
                            employees_failed.append(f'Row {row_num}: Invalid department "{department}". Valid departments: {", ".join(valid_departments)}')
                            continue
                        
                        # Check for duplicates
                        existing_employee = session.query(User).filter(
                            or_(
                                User.employee_id == employee_id,
                                User.email == email
                            )
                        ).first()
                        
                        if existing_employee:
                            employees_failed.append(f'Row {row_num}: Employee ID or email already exists')
                            continue
                        
                        # Create employee
                        employee = User()
                        
                        # Basic information
                        employee.employee_id = employee_id
                        employee.name = full_name
                        employee.real_name = full_name
                        employee.email = email
                        employee.department = department
                        employee.role = role
                        employee.password_hash = 'BULK_UPLOAD_USER'
                        employee.is_active = True
                        
                        # Optional fields with type conversion
                        employee.phone_number = str(row_data.get('Phone Number', '')).strip() or None
                        employee.designation = str(row_data.get('Designation', '')).strip() or None
                        employee.employee_type = str(row_data.get('Employee Type', '')).strip() or 'full_time'
                        employee.reporting_manager_id = str(row_data.get('Reporting Manager', '')).strip() or None
                        employee.gender = str(row_data.get('Gender', '')).strip() or None
                        employee.marital_status = str(row_data.get('Marital Status', '')).strip() or None
                        employee.nationality = str(row_data.get('Nationality', '')).strip() or None
                        employee.blood_group = str(row_data.get('Blood Group', '')).strip() or None
                        employee.previous_organisation = str(row_data.get('Previous Organisation', '')).strip() or None
                        employee.background_verification_status = str(row_data.get('Background Verification Status', '')).strip() or None
                        employee.discord_id = str(row_data.get('Discord ID', '')).strip() or None
                        
                        # Date fields - handle both "Join Date" and "Joining Date"
                        join_date_value = row_data.get('Join Date') or row_data.get('Joining Date')
                        if join_date_value:
                            try:
                                if isinstance(join_date_value, datetime):
                                    employee.join_date = join_date_value.date()
                                else:
                                    employee.join_date = datetime.strptime(str(join_date_value), '%Y-%m-%d').date()
                            except:
                                pass
                        
                        if row_data.get('Birth Date'):
                            try:
                                if isinstance(row_data['Birth Date'], datetime):
                                    employee.birth_date = row_data['Birth Date'].date()
                                else:
                                    employee.birth_date = datetime.strptime(str(row_data['Birth Date']), '%Y-%m-%d').date()
                            except:
                                pass
                        
                        if row_data.get('Confirmation Date'):
                            try:
                                if isinstance(row_data['Confirmation Date'], datetime):
                                    employee.confirmation_date = row_data['Confirmation Date'].date()
                                else:
                                    employee.confirmation_date = datetime.strptime(str(row_data['Confirmation Date']), '%Y-%m-%d').date()
                            except:
                                pass
                        
                        # Address information
                        employee.current_address_line1 = str(row_data.get('Current Address Line 1', '')).strip() or None
                        employee.current_address_line2 = str(row_data.get('Current Address Line 2', '')).strip() or None
                        employee.current_city = str(row_data.get('Current City', '')).strip() or None
                        employee.current_state = str(row_data.get('Current State', '')).strip() or None
                        employee.current_country = str(row_data.get('Current Country', '')).strip() or None
                        employee.current_postal_code = str(row_data.get('Current Postal Code', '')).strip() or None
                        
                        # Check if permanent address is same as current
                        same_as_current = str(row_data.get('Same As Current Address', '')).strip().lower() in ['yes', 'true', '1']
                        employee.same_as_current_address = same_as_current
                        
                        if same_as_current:
                            employee.permanent_address_line1 = employee.current_address_line1
                            employee.permanent_address_line2 = employee.current_address_line2
                            employee.permanent_city = employee.current_city
                            employee.permanent_state = employee.current_state
                            employee.permanent_country = employee.current_country
                            employee.permanent_postal_code = employee.current_postal_code
                        else:
                            employee.permanent_address_line1 = str(row_data.get('Permanent Address Line 1', '')).strip() or None
                            employee.permanent_address_line2 = str(row_data.get('Permanent Address Line 2', '')).strip() or None
                            employee.permanent_city = str(row_data.get('Permanent City', '')).strip() or None
                            employee.permanent_state = str(row_data.get('Permanent State', '')).strip() or None
                            employee.permanent_country = str(row_data.get('Permanent Country', '')).strip() or None
                            employee.permanent_postal_code = str(row_data.get('Permanent Postal Code', '')).strip() or None
                        
                        # Banking information
                        employee.bank_name = str(row_data.get('Bank Name', '')).strip() or None
                        employee.bank_account_number = str(row_data.get('Bank Account Number', '')).strip() or None
                        employee.bank_account_holder_name = str(row_data.get('Account Holder Name', '')).strip() or None
                        employee.ifsc_code = str(row_data.get('IFSC Code', '')).strip() or None
                        employee.branch_name = str(row_data.get('Branch Name', '')).strip() or None
                        
                        # Government IDs
                        employee.aadhar_number = str(row_data.get('Aadhar Number', '')).strip() or None
                        employee.pan_number = str(row_data.get('PAN Number', '')).strip() or None
                        employee.passport_number = str(row_data.get('Passport Number', '')).strip() or None
                        employee.voter_id_number = str(row_data.get('Voter ID', '')).strip() or None
                        
                        # Emergency contact
                        employee.emergency_contact_name = str(row_data.get('Emergency Contact Name', '')).strip() or None
                        employee.emergency_contact_phone = str(row_data.get('Emergency Contact Phone', '')).strip() or None
                        employee.emergency_contact_relation = str(row_data.get('Emergency Contact Relation', '')).strip() or None
                        
                        # Educational information
                        employee.highest_qualification = str(row_data.get('Highest Qualification', '')).strip() or None
                        employee.university_college = str(row_data.get('University/College', '')).strip() or None
                        employee.specialization = str(row_data.get('Specialization', '')).strip() or None
                        
                        # Numeric fields
                        if row_data.get('Graduation Year'):
                            try:
                                employee.graduation_year = int(float(str(row_data['Graduation Year'])))
                            except:
                                pass
                        
                        if row_data.get('Previous Experience (Years)'):
                            try:
                                employee.previous_experience_years = float(str(row_data['Previous Experience (Years)']))
                            except:
                                pass
                        
                        if row_data.get('Probation Period (Months)'):
                            try:
                                employee.probation_period_months = int(float(str(row_data['Probation Period (Months)'])))
                            except:
                                pass
                        
                        if row_data.get('Salary'):
                            try:
                                employee.salary = float(str(row_data['Salary']))
                            except:
                                pass
                        
                        # Skills and certifications
                        skills_text = str(row_data.get('Skills', '')).strip()
                        if skills_text:
                            skills_list = [skill.strip() for skill in skills_text.split(',') if skill.strip()]
                            employee.set_skills_list(skills_list)
                        
                        certifications_text = str(row_data.get('Certifications', '')).strip()
                        if certifications_text:
                            cert_list = [cert.strip() for cert in certifications_text.split(',') if cert.strip()]
                            employee.set_certifications_list(cert_list)
                        
                        # Additional fields
                        employee.work_location = str(row_data.get('Work Location', '')).strip() or None
                        employee.medical_conditions = str(row_data.get('Medical Conditions', '')).strip() or None
                        
                        # Calculate profile completion
                        employee.calculate_profile_completion()
                        
                        session.add(employee)
                        employees_added.append(f'{full_name} ({employee_id})')
                        
                    except Exception as e:
                        employees_failed.append(f'Row {row_num}: {str(e)}')
                        continue
                
                # Commit all successful additions
                session.commit()
                
                # Create audit log for bulk upload
                if employees_added:
                    create_smart_audit_log(
                        session=session,
                        user_id=current_user.discord_id or str(current_user.id),
                        action_type='bulk_create',
                        resource_type='employee',
                        resource_id='bulk_upload',
                        changes_summary=f"Bulk uploaded {len(employees_added)} employees: {', '.join(employees_added[:5])}{'...' if len(employees_added) > 5 else ''}",
                        ip_address=request.remote_addr,
                        user_agent=request.headers.get('User-Agent', 'Unknown')
                    )
                
                # Prepare success/error messages
                messages = []
                if employees_added:
                    messages.append(f'Successfully added {len(employees_added)} employees.')
                if employees_failed:
                    messages.append(f'{len(employees_failed)} rows failed. Please check the errors below.')
                
                for message in messages:
                    flash(message, 'success' if 'Successfully' in message else 'warning')
                
                # Store failed rows in flash messages for display
                if employees_failed:
                    # Display first few errors in flash messages
                    for error in employees_failed[:5]:  # Show first 5 errors
                        flash(error, 'error')
                    if len(employees_failed) > 5:
                        flash(f'... and {len(employees_failed) - 5} more errors.', 'error')
                
                return redirect(url_for('employees'))
                
            except Exception as e:
                session.rollback()
                flash(f'Error processing file: {str(e)}', 'error')
                return redirect(request.url)
            finally:
                session.close()
                
        except Exception as e:
            flash(f'Error reading Excel file: {str(e)}', 'error')
            return redirect(request.url)
    
    # GET request - show upload form
    return render_template('bulk_upload_employees.html')

@app.route('/employees/download-template')
@login_required
@require_permission('employees.download_template')
def download_employee_template():
    """Download Excel template for bulk employee upload"""
    try:
        import openpyxl
        from openpyxl.styles import Font, Alignment, PatternFill
        from openpyxl.worksheet.datavalidation import DataValidation
        from io import BytesIO
        
        # Create workbook and worksheet
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.title = "Employee Data"
    
        # Define headers with all employee fields
        headers = [
            'Employee ID', 'Full Name', 'Email', 'Phone Number', 'Department', 
            'Designation', 'Role', 'Employee Type', 'Reporting Manager', 'Joining Date', 'Birth Date',
            'Gender', 'Marital Status', 'Nationality', 'Blood Group',
            'Current Address Line 1', 'Current Address Line 2', 'Current City',
            'Current State', 'Current Country', 'Current Postal Code',
            'Permanent Address Line 1', 'Permanent Address Line 2', 'Permanent City',
            'Permanent State', 'Permanent Country', 'Permanent Postal Code',
            'Same As Current Address', 'Bank Name', 'Bank Account Number',
            'Account Holder Name', 'IFSC Code', 'Branch Name', 'Aadhar Number',
            'PAN Number', 'Passport Number', 'Voter ID',
            'Emergency Contact Name', 'Emergency Contact Phone', 'Emergency Contact Relation',
            'Highest Qualification', 'University/College', 'Graduation Year',
            'Specialization', 'Previous Experience (Years)', 'Previous Organisation', 'Background Verification Status', 'Skills', 'Certifications',
            'Work Location', 'Probation Period (Months)', 'Confirmation Date',
            'Salary', 'Medical Conditions', 'Discord ID'
        ]
        
        # Style for headers
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
        header_alignment = Alignment(horizontal="center", vertical="center")
        
        # Add headers to first row
        for col, header in enumerate(headers, 1):
            cell = sheet.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        # Add sample data in second row
        sample_data = [
            'MM001', 'John Doe', 'john.doe@company.com', '+91-9876543210', 'IT',
            'Software Developer', 'developer', 'full_time', 'MM999', '2024-01-15', '1990-05-20',
            'Male', 'Single', 'Indian', 'O+',
            '123 Main Street', 'Apartment 2B', 'Mumbai', 'Maharashtra', 'India', '400001',
            '456 Home Lane', 'Villa 5C', 'Pune', 'Maharashtra', 'India', '411001',
            'No', 'State Bank of India', '123456789012', 'John Doe', 'SBIN0001234', 'Mumbai Central',
            '123456789012', 'ABCDE1234F', 'P1234567', 'ABC1234567',
            'Jane Doe', '+91-9876543211', 'Sister',
            'Bachelor of Engineering', 'University of Mumbai', '2012',
            'Computer Science', '3.5', 'TechCorp Limited', 'Completed', 'Python, JavaScript, React', 'AWS Certified',
            'Mumbai Office', '6', '2024-07-15',
            '75000', 'None', '123456789012345678'
        ]
        
        for col, value in enumerate(sample_data, 1):
            sheet.cell(row=2, column=col, value=value)
        
        # Add dropdown data validation for specific columns
        # Get dynamic department names from database
        from models.database import get_department_names
        department_names = get_department_names(session)
        
        dropdown_configs = {
            'Department': department_names if department_names else ['IT', 'HR', 'Finance', 'Marketing', 'Operations', 'Sales', 'Support', 'Management'],
            'Role': ['employee', 'developer', 'designer', 'tester', 'content_writer', 'hr', 'management', 'admin'],
            'Employee Type': ['full_time', 'part_time', 'contract', 'intern'],
            'Gender': ['Male', 'Female', 'Other'],
            'Marital Status': ['Single', 'Married', 'Divorced', 'Widowed'],
            'Blood Group': ['A+', 'A-', 'B+', 'B-', 'O+', 'O-', 'AB+', 'AB-'],
            'Same As Current Address': ['Yes', 'No'],
            'Background Verification Status': ['Pending', 'In Progress', 'Completed', 'Failed', 'Not Required']
        }
        
        # Apply dropdowns to columns that have predefined values
        for col_num, header in enumerate(headers, 1):
            if header in dropdown_configs:
                # Create dropdown list as comma-separated string
                dropdown_list = ','.join(dropdown_configs[header])
                
                # Create data validation
                data_validation = DataValidation(
                    type="list",
                    formula1=f'"{dropdown_list}"',
                    allow_blank=True,
                    showDropDown=True,
                    showErrorMessage=True,
                    errorTitle="Invalid Entry",
                    error=f"Please select a value from the dropdown list: {', '.join(dropdown_configs[header])}"
                )
                
                # Apply validation to the entire column (starting from row 2, excluding header)
                column_letter = openpyxl.utils.get_column_letter(col_num)
                data_validation.add(f"{column_letter}2:{column_letter}1000")  # Apply to first 1000 rows
                sheet.add_data_validation(data_validation)
        
        # Auto-adjust column widths
        for column in sheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 30)  # Cap at 30 characters
            sheet.column_dimensions[column_letter].width = adjusted_width
        
        # Add instructions sheet
        instructions_sheet = workbook.create_sheet(title="Instructions")
        
        instructions = [
            ["BULK EMPLOYEE UPLOAD INSTRUCTIONS", ""],
            ["", ""],
            ["Required Fields (must be filled):", ""],
            ["• Employee ID", "Unique identifier (e.g., MM001, MM002)"],
            ["• Full Name", "Employee's complete name"],
            ["• Email", "Unique email address"],
            ["• Department", "IT, HR, Finance, Marketing, Operations, Sales, Support, Management"],
            ["• Role", "employee, developer, designer, tester, content_writer, hr, management, admin"],
            ["", ""],
            ["Optional Fields:", ""],
            ["• Phone Number", "Contact number with country code"],
            ["• Designation", "Job title"],
            ["• Employee Type", "Dropdown: full_time, part_time, contract, intern"],
            ["• Reporting Manager", "Employee ID of the reporting manager"],
            ["• Joining Date", "Format: YYYY-MM-DD (e.g., 2024-01-15)"],
            ["• Birth Date", "Format: YYYY-MM-DD (e.g., 1990-05-20)"],
            ["• Gender", "Dropdown: Male, Female, Other"],
            ["• Marital Status", "Dropdown: Single, Married, Divorced, Widowed"],
            ["• Blood Group", "Dropdown: A+, A-, B+, B-, O+, O-, AB+, AB-"],
            ["• Same As Current Address", "Dropdown: Yes/No"],
            ["• Previous Organisation", "Name of previous company/employer"],
            ["• Background Verification Status", "Dropdown: Pending, In Progress, Completed, Failed, Not Required"],
            ["• Skills", "Comma-separated (e.g., Python, JavaScript, React)"],
            ["• Certifications", "Comma-separated (e.g., AWS Certified, PMP)"],
            ["• Salary", "Monthly salary amount"],
            ["• Discord ID", "For Discord bot integration"],
            ["", ""],
            ["Important Notes:", ""],
            ["• Employee ID must be unique and follow MM### format", ""],
            ["• Email addresses must be unique", ""],
            ["• Date format should be YYYY-MM-DD", ""],
            ["• Remove the sample data row before uploading", ""],
            ["• All text fields are case-sensitive", ""],
            ["• Blank optional fields will be left empty", ""],
            ["• Skills and certifications should be comma-separated", ""],
            ["• File should be saved as .xlsx format", ""]
        ]
        
        for row_num, instruction_row in enumerate(instructions, 1):
            if len(instruction_row) >= 2:
                instruction = instruction_row[0]
                note = instruction_row[1]
            else:
                instruction = instruction_row[0] if len(instruction_row) > 0 else ""
                note = ""
            
            instructions_sheet.cell(row=row_num, column=1, value=instruction)
            instructions_sheet.cell(row=row_num, column=2, value=note)
            
            if "INSTRUCTIONS" in instruction:
                instructions_sheet.cell(row=row_num, column=1).font = Font(bold=True, size=14)
            elif instruction.endswith(":") and instruction not in ["", " "]:
                instructions_sheet.cell(row=row_num, column=1).font = Font(bold=True)
        
        # Auto-adjust column widths for instructions
        for column in instructions_sheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            instructions_sheet.column_dimensions[column_letter].width = adjusted_width
        
        # Save to BytesIO
        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        
        # Generate filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"employee_bulk_upload_template_{timestamp}.xlsx"
        
        # Create response
        response = make_response(output.read())
        response.headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        return response
        
    except Exception as e:
        flash(f'Error generating template: {str(e)}', 'error')
        return redirect(url_for('employees'))

# NEW: CSV Export for Employees
@app.route('/employees/export')
@login_required
@require_permission('employees.export')
def export_employees_csv():
    
    session = get_db_session()
    try:
        # Get filter parameters
        include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
        department_filter = request.args.get('department') if request.args.get('department') else None
        
        # Export employees to CSV
        from models.database import export_employees_to_csv
        csv_data, filename = export_employees_to_csv(
            session=session,
            include_inactive=include_inactive,
            department_filter=department_filter
        )
        
        if not csv_data:
            flash('No employees found to export.', 'warning')
            return redirect(url_for('employees'))
        
        # Create audit log entry
        from models.database import create_smart_audit_log
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='export',
            resource_type='employees',
            changes_summary=f"Exported employee data to CSV (Include inactive: {include_inactive}, Department: {department_filter or 'All'})",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
        # Create response with CSV data
        from flask import Response
        response = Response(
            csv_data,
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename={filename}'}
        )
        
        return response
        
    except Exception as e:
        flash(f'Error exporting employees: {str(e)}', 'error')
        return redirect(url_for('employees'))
    finally:
        session.close()

@app.route('/employees/<int:employee_id>/export')
@login_required
@require_permission('employees.export')
def export_individual_employee(employee_id):
    """Export individual employee data to CSV"""
    from io import StringIO
    import csv
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        
        # Create CSV data for individual employee
        output = StringIO()
        writer = csv.writer(output)
        
        # Convert employee to CSV format using the existing to_csv_dict method
        employee_data = employee.to_csv_dict()
        
        # Write headers (use the keys from to_csv_dict as they are properly formatted)
        csv_headers = list(employee_data.keys())
        writer.writerow(csv_headers)
        
        # Write employee data row
        row = [str(employee_data[key]) if employee_data[key] is not None else '' for key in csv_headers]
        writer.writerow(row)
        
        # Create response
        csv_data = output.getvalue()
        output.close()
        
        # Generate filename
        employee_name_safe = "".join(c for c in employee.name if c.isalnum() or c in (' ', '-', '_')).rstrip()
        employee_name_safe = employee_name_safe.replace(' ', '_')
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"employee_{employee_name_safe}_{timestamp}.csv"
        
        # Create response
        response = make_response(csv_data)
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = f'attachment; filename="{filename}"'
        
        return response
        
    except Exception as e:
        flash(f'Error exporting employee data: {str(e)}', 'error')
        return redirect(url_for('view_employee', employee_id=employee_id))
    finally:
        session.close()

@app.route('/employees/<int:employee_id>/edit', methods=['GET', 'POST'])
@login_required
@require_permission('employees.edit')
def edit_employee(employee_id):
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        
        if request.method == 'POST':
            # Debug logging
            print(f"=== FORM SUBMISSION DEBUG ===")
            print(f"Form data received: {dict(request.form)}")
            print(f"Request method: {request.method}")
            print(f"Employee ID: {employee_id}")
            
            # Update basic employee information
            discord_id_value = request.form.get('discord_id')
            employee.discord_id = discord_id_value if discord_id_value and discord_id_value.strip() else None
            employee.real_name = request.form['name']
            employee.name = request.form['name']
            employee.email = request.form.get('email')
            employee.department = request.form.get('department')
            employee.join_date = datetime.strptime(request.form['join_date'], '%Y-%m-%d').date() if request.form.get('join_date') else None
            employee.birth_date = datetime.strptime(request.form['birth_date'], '%Y-%m-%d').date() if request.form.get('birth_date') else None
            employee.salary = float(request.form['salary']) if request.form.get('salary') else None
            
            # Update enhanced employee fields
            employee.employee_id = request.form.get('employee_id')
            employee.phone_number = request.form.get('phone_number')
            employee.designation = request.form.get('designation')
            employee.employee_type = request.form.get('employee_type', 'full_time')
            employee.gender = request.form.get('gender')
            employee.marital_status = request.form.get('marital_status')
            employee.nationality = request.form.get('nationality')
            employee.blood_group = request.form.get('blood_group')
            
            # Emergency contact information
            employee.emergency_contact_name = request.form.get('emergency_contact_name')
            employee.emergency_contact_phone = request.form.get('emergency_contact_phone')
            employee.emergency_contact_relation = request.form.get('emergency_contact_relation')
            
            # Address information
            employee.current_address_line1 = request.form.get('current_address_line1')
            employee.current_address_line2 = request.form.get('current_address_line2')
            employee.current_city = request.form.get('current_city')
            employee.current_state = request.form.get('current_state')
            employee.current_country = request.form.get('current_country')
            employee.current_postal_code = request.form.get('current_postal_code')
            
            # Check if permanent address is same as current
            same_as_current = request.form.get('same_as_current_address') == 'on'
            employee.same_as_current_address = same_as_current
            
            if same_as_current:
                employee.permanent_address_line1 = employee.current_address_line1
                employee.permanent_address_line2 = employee.current_address_line2
                employee.permanent_city = employee.current_city
                employee.permanent_state = employee.current_state
                employee.permanent_country = employee.current_country
                employee.permanent_postal_code = employee.current_postal_code
            else:
                employee.permanent_address_line1 = request.form.get('permanent_address_line1')
                employee.permanent_address_line2 = request.form.get('permanent_address_line2')
                employee.permanent_city = request.form.get('permanent_city')
                employee.permanent_state = request.form.get('permanent_state')
                employee.permanent_country = request.form.get('permanent_country')
                employee.permanent_postal_code = request.form.get('permanent_postal_code')
            
            # Banking information
            employee.bank_name = request.form.get('bank_name')
            employee.bank_account_number = request.form.get('bank_account_number')
            employee.bank_account_holder_name = request.form.get('bank_account_holder_name')
            employee.ifsc_code = request.form.get('ifsc_code')
            employee.branch_name = request.form.get('branch_name')
            
            # Government ID information
            employee.aadhar_number = request.form.get('aadhar_number')
            employee.pan_number = request.form.get('pan_number')
            employee.passport_number = request.form.get('passport_number')
            employee.driving_license_number = request.form.get('driving_license_number')
            employee.voter_id_number = request.form.get('voter_id_number')
            
            # Professional information
            employee.reporting_manager_id = request.form.get('reporting_manager_id')
            employee.work_location = request.form.get('work_location')
            employee.probation_period_months = int(request.form.get('probation_period_months')) if request.form.get('probation_period_months') else None
            employee.confirmation_date = datetime.strptime(request.form['confirmation_date'], '%Y-%m-%d').date() if request.form.get('confirmation_date') else None
            
            # Educational information
            employee.highest_qualification = request.form.get('highest_qualification')
            employee.university_college = request.form.get('university_college')
            employee.graduation_year = int(request.form.get('graduation_year')) if request.form.get('graduation_year') else None
            employee.specialization = request.form.get('specialization')
            employee.previous_experience_years = float(request.form.get('previous_experience_years')) if request.form.get('previous_experience_years') else None
            employee.previous_organisation = request.form.get('previous_organisation')
            employee.background_verification_status = request.form.get('background_verification_status')
            
            # Skills and certifications (handle as comma-separated values)
            skills_text = request.form.get('skills', '')
            if skills_text.strip():
                skills_list = [skill.strip() for skill in skills_text.split(',') if skill.strip()]
                employee.set_skills_list(skills_list)
            else:
                employee.skills = None
                
            certifications_text = request.form.get('certifications', '')
            if certifications_text.strip():
                cert_list = [cert.strip() for cert in certifications_text.split(',') if cert.strip()]
                employee.set_certifications_list(cert_list)
            else:
                employee.certifications = None
            
            # Additional information
            employee.medical_conditions = request.form.get('medical_conditions')
            
            # Calculate profile completion
            employee.calculate_profile_completion()
            
            # Role change validation with hierarchy enforcement
            new_role = request.form.get('role', 'employee')
            old_role = employee.role
            
            # Define role hierarchy levels (higher number = higher authority)
            role_levels = {'employee': 1, 'hr': 2, 'management': 3, 'admin': 4}
            current_user_level = role_levels.get(current_user.role, 1)
            target_user_level = role_levels.get(old_role, 1)
            new_role_level = role_levels.get(new_role, 1)
            
            # Role change rules:
            # 1. Only admins can change roles to admin or management
            # 2. Users cannot promote above their own level
            # 3. Users cannot change roles of users at or above their level (except admins changing other admins)
            # 4. Admins can change any role but cannot demote themselves
            
            if new_role != old_role:
                if current_user.role == 'admin':
                    # Admin restrictions: can't demote themselves
                    if employee.discord_id == current_user.discord_id and old_role == 'admin' and new_role != 'admin':
                        flash('You cannot demote yourself from admin role. Ask another admin to do this.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    # Admin restrictions: can't demote the last admin
                    if old_role == 'admin' and new_role != 'admin':
                        active_admin_count = session.query(User).filter_by(role='admin', is_active=True).count()
                        if active_admin_count <= 1:
                            flash('Cannot demote the last admin. Promote another user to admin first.', 'error')
                            return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    # Admin can change any role
                    employee.role = new_role
                    
                elif current_user.role == 'management':
                    # Management restrictions: can manage employee and HR roles
                    if target_user_level >= current_user_level:
                        flash('You cannot modify roles of admin or other management users.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                     
                    if new_role_level >= current_user_level:
                        flash('You cannot promote users to management or admin roles.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    if new_role not in ['employee', 'developer', 'designer', 'tester', 'content_writer']:
                        flash('You can only assign employee and technical roles.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    employee.role = new_role
                    
                elif current_user.role == 'hr':
                    # HR restrictions: can only manage employee roles
                    if target_user_level > current_user_level:
                        flash('You cannot modify roles of management or admin users.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    if new_role_level >= current_user_level:
                        flash('You cannot promote users to management or admin roles.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    if new_role not in ['employee', 'developer', 'designer', 'tester', 'content_writer']:
                        flash('You can only assign employee and technical roles.', 'error')
                        return redirect(url_for('edit_employee', employee_id=employee_id))
                    
                    employee.role = new_role
                    
                else:
                    flash('You do not have permission to change user roles.', 'error')
                    return redirect(url_for('edit_employee', employee_id=employee_id))
            
            # Admin and HR can change active status
            old_status = employee.is_active
            if current_user.role in ['admin', 'hr']:
                employee.is_active = request.form.get('is_active') == 'on'
            
            # Prepare audit log details
            changes = []
            
            # Track specific changes for audit log
            if new_role != old_role:
                changes.append(f"Role: {old_role} → {new_role}")
            
            if current_user.role == 'admin' and old_status != employee.is_active:
                status_change = "activated" if employee.is_active else "deactivated"
                changes.append(f"Status: {status_change}")
            
            # Track other significant changes
            form_fields = {
                'name': request.form.get('name', ''),
                'email': request.form.get('email', ''),
                'department': request.form.get('department', ''),
                'discord_id': request.form.get('discord_id', ''),
                'salary': request.form.get('salary', '')
            }
            
            # Note: We're not tracking all field changes to avoid cluttering audit log
            # Only track the most significant ones
            if form_fields['name'] != (employee.real_name or ''):
                changes.append(f"Name updated")
            if form_fields['email'] != (employee.email or ''):
                changes.append(f"Email updated")
            if form_fields['department'] != (employee.department or ''):
                changes.append(f"Department updated")
            
            session.commit()
            
            # Create audit log entry
            if changes:
                changes_summary = "; ".join(changes)
                create_smart_audit_log(
                    session=session,
                    user_id=current_user.discord_id or str(current_user.id),
                    action_type='update',
                    resource_type='employee',
                    resource_id=str(employee.id),
                    changes_summary=f"Updated employee {employee.name}: {changes_summary}",
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent', 'Unknown')
                )
            
            flash('Employee updated successfully!', 'success')
            return redirect(url_for('employees'))
        
        # Get managers for reporting manager dropdown
        managers = session.query(User).filter(
            User.role.in_(['admin', 'hr', 'management']),
            User.is_active == True,
            User.id != employee_id  # Don't include the employee themselves
        ).all()
        
        today = datetime.now().date()
        # Get active departments for the dropdown
        departments = get_department_names(session)
        
        return render_template('edit_employee.html', employee=employee, managers=managers, today=today, departments=departments)
    except Exception as e:
        session.rollback()
        flash(f'Error updating employee: {str(e)}', 'error')
        return redirect(url_for('employees'))
    finally:
        session.close()

@app.route('/employees/<int:employee_id>/view')
@login_required
@require_permission('employees.view')
def view_employee(employee_id):
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            flash('Employee not found.', 'error')
            return redirect(url_for('employees'))
        
        # Get additional employee statistics
        today = datetime.now().date()
        
        # Calculate years of service
        years_of_service = None
        if employee.join_date:
            join_date = employee.join_date.date() if hasattr(employee.join_date, 'date') else employee.join_date
            tenure_days = (today - join_date).days
            years_of_service = round(tenure_days / 365.25, 1)
        
        # Add years_of_service to employee object for template access
        employee.years_of_service = years_of_service
        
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
        employee.report_manager_name = get_user_display_name(session , employee.reporting_manager_id)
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
@require_permission('employees.delete')
def delete_employee(employee_id):
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        # Soft delete - deactivate instead of hard delete
        employee.is_active = False
        session.commit()
        
        # Create audit log entry
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='delete',
            resource_type='employee',
            resource_id=str(employee.id),
            changes_summary=f"Employee {employee.name} deactivated (soft delete)",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
        return jsonify({'success': True, 'message': 'Employee deactivated successfully'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'message': f'Error deactivating employee: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/employees/<int:employee_id>/toggle_status', methods=['POST'])
@login_required
@require_permission('employees.toggle_status')
def toggle_employee_status(employee_id):
    """Toggle employee active/inactive status (Admin only)"""
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        # Safety check: Prevent admin from disabling themselves
        if employee.discord_id == current_user.discord_id and employee.is_active:
            return jsonify({
                'success': False, 
                'message': 'You cannot disable your own account. Ask another admin to do this if needed.'
            }), 400
        
        # Safety check: Prevent disabling the last active admin
        if employee.role == 'admin' and employee.is_active:
            active_admin_count = session.query(User).filter_by(role='admin', is_active=True).count()
            if active_admin_count <= 1:
                return jsonify({
                    'success': False, 
                    'message': 'Cannot disable the last active admin. Create another admin first.'
                }), 400
        
        # Toggle status
        employee.is_active = not employee.is_active
        status_text = 'activated' if employee.is_active else 'deactivated'
        
        session.commit()
        
        # Create audit log entry
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='update',
            resource_type='employee',
            resource_id=str(employee.id),
            changes_summary=f"Employee {employee.name} {status_text}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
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
@require_permission('employees.change_role')
def change_employee_role(employee_id):
    """Change employee role (Admin only)"""
    
    data = request.get_json()
    new_role = data.get('role')
    
    if new_role not in ['employee', 'developer', 'designer', 'tester', 'content_writer', 'hr', 'management', 'admin' ,'receptionist']:
        return jsonify({'success': False, 'message': 'Invalid role specified'}), 400
    
    session = get_db_session()
    try:
        employee = session.get(User, employee_id)
        if not employee:
            return jsonify({'success': False, 'message': 'Employee not found'}), 404
        
        old_role = employee.role
        
        # Safety check: Prevent admin from demoting themselves from admin role
        if (employee.discord_id == current_user.discord_id and 
            old_role == 'admin' and new_role != 'admin'):
            return jsonify({
                'success': False, 
                'message': 'You cannot demote yourself from admin role. Ask another admin to do this if needed.'
            }), 400
        
        # Safety check: Prevent demoting the last admin
        if old_role == 'admin' and new_role != 'admin':
            active_admin_count = session.query(User).filter_by(role='admin', is_active=True).count()
            if active_admin_count <= 1:
                return jsonify({
                    'success': False, 
                    'message': 'Cannot demote the last admin. Promote another user to admin first.'
                }), 400
        
        employee.role = new_role
        session.commit()
        
        # Create audit log entry
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='update',
            resource_type='employee',
            resource_id=str(employee.id),
            changes_summary=f"Role changed for {employee.name}: {old_role} → {new_role}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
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
@require_permission('tasks')
def tasks():
    session = get_db_session()
    try:
        if current_user.role in ['admin', 'hr', 'management']:
            tasks = session.query(Task).join(Project).all()
        else:
            tasks = session.query(Task).join(Project).filter(Task.assigned_to == current_user.discord_id).all()
        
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
@require_permission('tasks.add')
def add_task():
    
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
@require_permission('leaves')
def leaves():
    session = get_db_session()
    try:
        # Pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 10  # Number of leaves per page
        
        # Get filter parameters
        search = request.args.get('search', '').strip()
        status_filter = request.args.get('status', '').strip()
        type_filter = request.args.get('type', '').strip()
        start_date_filter = request.args.get('start_date', '').strip()
        end_date_filter = request.args.get('end_date', '').strip()
        
        # Get base query based on user role
        if current_user.role in ['admin', 'hr', 'management']:
            base_query = session.query(LeaveRequest)
        else:
            base_query = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id)
        
        # Apply filters
        if search:
            # Join with User table for name search, using distinct to avoid duplicates
            base_query = base_query.join(User, LeaveRequest.user_id == User.discord_id).filter(
                User.name.ilike(f'%{search}%')
            ).distinct()
        
        if status_filter:
            base_query = base_query.filter(LeaveRequest.status == status_filter)
        
        if type_filter:
            base_query = base_query.filter(LeaveRequest.leave_type == type_filter)
        
        # Date range filtering
        if start_date_filter or end_date_filter:
            from datetime import datetime
            if start_date_filter:
                try:
                    start_date = datetime.strptime(start_date_filter, '%Y-%m-%d')
                    base_query = base_query.filter(LeaveRequest.end_date >= start_date)
                except ValueError:
                    pass
            if end_date_filter:
                try:
                    end_date = datetime.strptime(end_date_filter, '%Y-%m-%d')
                    # Add one day to include the full end date
                    from datetime import timedelta
                    end_date = end_date + timedelta(days=1)
                    base_query = base_query.filter(LeaveRequest.start_date < end_date)
                except ValueError:
                    pass
        
        # Apply ordering
        base_query = base_query.order_by(LeaveRequest.created_at.desc())
        
        # Get total count for pagination (before pagination)
        total = base_query.count()
        
        # Apply pagination
        leaves = base_query.offset((page - 1) * per_page).limit(per_page).all()

        # Add user names and employee data to each leave request
        for leave in leaves:
            leave.user_name = leave.get_user_name(session)
            if leave.approved_by:
                leave.approved_by_name = leave.get_approved_by_name(session)
            else:
                leave.approved_by_name = None
            
            # Create a mock employee object for template compatibility
            employee_user = session.query(User).filter_by(discord_id=leave.user_id).first()
            if employee_user:
                class MockEmployee:
                    def __init__(self, user):
                        self.name = user.name
                        self.email = user.email
                        self.id = user.id
                # Use setattr to bypass property restrictions
                setattr(leave, 'employee', MockEmployee(employee_user))
            else:
                class MockEmployee:
                    def __init__(self):
                        self.name = "Unknown Employee"
                        self.email = "No email"
                        self.id = None
                # Use setattr to bypass property restrictions
                setattr(leave, 'employee', MockEmployee())

        # Create pagination object
        class PaginationHelper:
            def __init__(self, page, per_page, total, items):
                self.page = page
                self.per_page = per_page
                self.total = total
                self.items = items
                self.pages = (total + per_page - 1) // per_page
                self.has_prev = page > 1
                self.has_next = page < self.pages
                self.prev_num = page - 1 if self.has_prev else None
                self.next_num = page + 1 if self.has_next else None
            
            def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
                last = self.pages
                for num in range(1, last + 1):
                    if num <= left_edge or \
                       (self.page - left_current - 1 < num < self.page + right_current) or \
                       num > last - right_edge:
                        yield num

        pagination = PaginationHelper(page, per_page, total, leaves)

        # Calculate leave statistics for dashboard
        if current_user.role in ['admin', 'hr', 'management']:
            # Global statistics for admin/hr
            total_requests = session.query(LeaveRequest).count()
            pending_requests = session.query(LeaveRequest).filter_by(status='pending').count()
            approved_requests = session.query(LeaveRequest).filter_by(status='approved').count()
            rejected_requests = session.query(LeaveRequest).filter_by(status='rejected').count()
            cancelled_requests = session.query(LeaveRequest).filter_by(status='cancelled').count()
        else:
            # Personal statistics for employees
            total_requests = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id).count()
            pending_requests = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id, status='pending').count()
            approved_requests = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id, status='approved').count()
            rejected_requests = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id, status='rejected').count()
            cancelled_requests = session.query(LeaveRequest).filter_by(user_id=current_user.discord_id, status='cancelled').count()

        leave_statistics = {
            'total_requests': total_requests,
            'pending_requests': pending_requests,
            'approved_requests': approved_requests,
            'rejected_requests': rejected_requests,
            'cancelled_requests': cancelled_requests
        }

        # Get all employees for filtering (admin/hr only)
        employees = []
        if current_user.role in ['admin', 'hr', 'management']:
            employees = session.query(User).filter_by(is_active=True).order_by(User.name).all()

        # Pass filter values to template for preserving in pagination links
        filter_params = {
            'search': search,
            'status': status_filter,
            'type': type_filter,
            'start_date': start_date_filter,
            'end_date': end_date_filter
        }

        return render_template('leaves.html', 
                             leaves=leaves,
                             pagination=pagination,
                             leave_statistics=leave_statistics,
                             employees=employees,
                             filter_params=filter_params)
                             
    except Exception as e:
        logger.error(f"Error loading leaves page: {str(e)}", exc_info=True)
        flash(f'Error loading leaves: {str(e)}', 'error')
        filter_params = {
            'search': '',
            'status': '',
            'type': '',
            'start_date': '',
            'end_date': ''
        }
        return render_template('leaves.html', leaves=[], pagination=None, leave_statistics=None, employees=[], filter_params=filter_params)
    finally:
        session.close()

@app.route('/leaves/request', methods=['GET', 'POST'])
@login_required
@require_permission('leaves.request')
def request_leave():
    session = get_db_session()
    try:
        if request.method == 'POST':
            user_id = current_user.discord_id or str(current_user.id)
            start_date = datetime.strptime(request.form['start_date'], '%Y-%m-%d')
            end_date = datetime.strptime(request.form['end_date'], '%Y-%m-%d')
            leave_type = request.form.get('leave_type', 'annual')
            half_day = bool(request.form.get('half_day'))
            half_day_type = request.form.get('half_day_type') if half_day else None
            reason = request.form['reason']

            allow_without_balance = leave_type in ['lwp', 'comp_off']
            
            # Check probation - if user hasn't completed probation, only allow LWP/Comp Off
            if not current_user.probation_completed and not allow_without_balance:
                flash('Paid leaves are only available after the probation period is completed. Contact HR for any issues', 'error')
                return redirect(url_for('request_leave'))

            # Use a temporary LeaveRequest to check duration for balance check
            temp_leave_request = LeaveRequest(
                user_id=user_id,
                start_date=start_date,
                end_date=end_date,
                reason=reason,
                leave_type=leave_type,
                half_day=half_day,
                half_day_type=half_day_type,
            )
            
            duration_days = temp_leave_request.get_duration_days()
            leave_balance = get_or_create_user_leave_balance(session, user_id, start_date.year)
            
            # Check leave balance based on leave type
            if not allow_without_balance and not leave_balance.can_apply_leave(leave_type, duration_days, current_user):
                if leave_type == 'earned_leave':
                    if not current_user.probation_completed:
                        flash('Earned Leave is only available after probation completion.', 'error')
                    else:
                        flash(f'Insufficient Earned Leave balance. You have {leave_balance.earned_leaves_remaining} days remaining.', 'error')
                elif leave_type == 'casual_leave':
                    flash(f'Insufficient Casual Leave balance. You have {leave_balance.casual_leaves_remaining} days remaining.', 'error')
                elif leave_type == 'sick_leave':
                    flash(f'Insufficient Sick Leave balance. You have {leave_balance.sick_leaves_remaining} days remaining.', 'error')
                elif leave_type == 'comp_off':
                    flash(f'Insufficient Compensatory Off balance. You have {leave_balance.comp_off_remaining} days remaining.', 'error')
                return redirect(url_for('request_leave'))

            # Now create and add the real LeaveRequest
            leave_request = LeaveRequest(
                user_id=user_id,
                start_date=start_date,
                end_date=end_date,
                reason=reason,
                leave_type=leave_type,
                half_day=half_day,
                half_day_type=half_day_type,
            )
            session.add(leave_request)

            # Use the model's method to get the correct duration (handles half-day)
            duration_days = leave_request.get_duration_days()

            # Update leave balance (add to pending) only for paid leaves
            if not allow_without_balance:
                update_leave_balance_on_request(session, user_id, leave_type, duration_days, start_date.year)

            session.commit()

            # Send Discord notification to HR/Admin about new leave request
            try:
                from utils.discord_messaging import send_discord_notification
                # Calculate leave duration using the proper method
                start_date_val = leave_request.start_date
                end_date_val = leave_request.end_date
                duration = leave_request.get_duration_days()
                hr_admins = session.query(User).filter(
                    User.role.in_(['admin', 'hr', 'management']),
                    User.discord_id.isnot(None),
                    User.is_active == True
                ).all()
                for hr_user in hr_admins:
                    message_data = {
                        'title': '📅 New Leave Request Submitted',
                        'description': f'A new leave request has been submitted and requires your review.',
                        'fields': [
                            {'name': '👤 Employee', 'value': current_user.name, 'inline': True},
                            {'name': '📅 Duration', 'value': f'{duration} day{"s" if duration != 1 and duration != 0.5 else ""}', 'inline': True},
                            {'name': '📊 Dates', 'value': f'{start_date_val.strftime("%b %d")} - {end_date_val.strftime("%b %d, %Y")}', 'inline': False},
                            {'name': '🏷️ Type', 'value': f'{leave_type.title()}{" (Half Day)" if leave_request.half_day else ""}', 'inline': True},
                            {'name': '📝 Reason', 'value': leave_request.reason[:200] + ('...' if len(leave_request.reason) > 200 else ''), 'inline': False},
                            {'name': '🔗 Action Required', 'value': 'Please review and approve/reject this request in the HR Portal', 'inline': False}
                        ],
                        'color': 0xF39C12,  # Orange
                        'footer': 'HR Portal • Leave Management'
                    }
                    send_discord_notification(
                        hr_user.discord_id,
                        'leave_request_submitted',
                        '📅 New Leave Request',
                        f'{current_user.name} submitted a leave request',
                        message_data,
                        'normal'
                    )
            except Exception as e:
                logger.warning(f"Failed to send Discord notification for leave request: {e}")

            # Create web notifications for HR/Admin users
            try:
                hr_admins = session.query(User).filter(
                    User.role.in_(['admin', 'hr', 'management']),
                    User.is_active == True
                ).all()
                for hr_user in hr_admins:
                    create_web_notification(
                        session=session,
                        user_id=hr_user.discord_id,
                        title=f"New Leave Request: {current_user.name}",
                        message=f"{current_user.name} submitted a {duration_days}-day {leave_type} leave request from {start_date.strftime('%b %d')} to {end_date.strftime('%b %d, %Y')}. Reason: {leave_request.reason[:100]}{'...' if len(leave_request.reason) > 100 else ''}",
                        notification_type='leave',
                        priority='high',
                        icon='📅',
                        color='orange',
                        action_url=f'/leaves',
                        action_text='Review Request',
                        related_id=str(leave_request.id)
                    )
                logger.info(f"Created web notifications for {len(hr_admins)} HR/Admin users about leave request {leave_request.id}")
            except Exception as e:
                logger.warning(f"Failed to create web notifications for leave request: {e}")

            flash('Leave request submitted successfully!', 'success')
            return redirect(url_for('leaves'))

        # For GET request, get user's leave statistics
        user_id = current_user.discord_id or str(current_user.id)
        leave_balance = get_or_create_user_leave_balance(session, user_id)
        
        # Calculate total allocated leaves (EL + CL + SL)
        total_allocated = (leave_balance.earned_leaves_allocated + 
                          leave_balance.casual_leaves_allocated + 
                          leave_balance.sick_leaves_allocated)
        
        # Calculate total used leaves
        total_used = (leave_balance.earned_leaves_used + 
                     leave_balance.casual_leaves_used + 
                     leave_balance.sick_leaves_used)
        
        # Calculate total pending leaves
        total_pending = (leave_balance.earned_leaves_pending + 
                        leave_balance.casual_leaves_pending + 
                        leave_balance.sick_leaves_pending)
        
        # Calculate total remaining leaves
        total_remaining = (leave_balance.earned_leaves_remaining + 
                          leave_balance.casual_leaves_remaining + 
                          leave_balance.sick_leaves_remaining)
        
        user_stats = {
            'leave_days_used': total_used,
            'leave_days_total': total_allocated,
            'leave_days_pending': total_pending,
            'leave_days_remaining': total_remaining,
            # Individual leave types
            'earned_leave_remaining': leave_balance.earned_leaves_remaining,
            'earned_leave_total': leave_balance.earned_leaves_allocated + leave_balance.earned_leaves_carried_forward,
            'casual_leave_remaining': leave_balance.casual_leaves_remaining,
            'casual_leave_total': leave_balance.casual_leaves_allocated,
            'sick_leave_remaining': leave_balance.sick_leaves_remaining,
            'sick_leave_total': leave_balance.sick_leaves_allocated,
            'comp_off_remaining': leave_balance.comp_off_remaining,
            'comp_off_total': leave_balance.comp_off_available
        }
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
@require_permission('attendance')
def attendance():
    session = get_db_session()
    try:
        # Pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 20
        
        # Filter parameters
        search_query = request.args.get('search', '').strip()
        date_from = request.args.get('date_from', '').strip()
        date_to = request.args.get('date_to', '').strip()
        
        # Show range view with empty records when BOTH date filters are applied
        # This works for both admin/HR and regular employees
        show_range_view = date_from and date_to
        
        if show_range_view:
            # Determine which user(s) to show
            if current_user.role in ['admin', 'hr', 'management'] and search_query:
                # Admin searching for specific employee
                matching_user = session.query(User).filter(
                    User.name.ilike(f'%{search_query}%')
                ).first()
                
                if matching_user:
                    return render_date_range_view(
                        session, 
                        matching_user.discord_id, 
                        date_from, 
                        date_to,
                        current_user
                    )
                else:
                    flash('No employee found matching your search.', 'warning')
                    return redirect(url_for('attendance'))
            elif current_user.role in ['admin', 'hr', 'management']:
                # Admin without specific employee search - show message
                flash('Please search for a specific employee to view date range.', 'info')
                return redirect(url_for('attendance'))
            else:
                # Regular employee viewing their own data
                return render_date_range_view(
                    session, 
                    current_user.discord_id, 
                    date_from, 
                    date_to,
                    current_user
                )
        
        # Regular paginated view for admin/HR or employee without date filters
        if current_user.role in ['admin', 'hr', 'management']:
            base_query = session.query(Attendance)
            
            # If no date filters applied, default to last 3 days for performance
            if not date_from and not date_to:
                three_days_ago = (get_ist_now() - timedelta(days=3)).date()
                base_query = base_query.filter(Attendance.date >= three_days_ago)
        else:
            base_query = session.query(Attendance).filter_by(user_id=current_user.discord_id)
        
        # Apply search filter (only for admin/hr/management)
        if search_query and current_user.role in ['admin', 'hr', 'management']:
            matching_users = session.query(User.discord_id).filter(
                User.name.ilike(f'%{search_query}%')
            ).all()
            user_ids = [user[0] for user in matching_users]
            
            if user_ids:
                base_query = base_query.filter(Attendance.user_id.in_(user_ids))
            else:
                base_query = base_query.filter(Attendance.user_id == None)
        
        # Apply date range filters
        if date_from:
            try:
                date_from_obj = datetime.strptime(date_from, '%Y-%m-%d').date()
                base_query = base_query.filter(Attendance.date >= date_from_obj)
            except ValueError:
                pass
        
        if date_to:
            try:
                date_to_obj = datetime.strptime(date_to, '%Y-%m-%d').date()
                base_query = base_query.filter(Attendance.date <= date_to_obj)
            except ValueError:
                pass
        
        # Order by date descending
        base_query = base_query.order_by(Attendance.date.desc())
        
        # Get total count for pagination
        total = base_query.count()
        
        # Calculate offset
        offset = (page - 1) * per_page
        
        # Get paginated results
        attendance_items = base_query.offset(offset).limit(per_page).all()
        
        # Create pagination object
        class PaginationHelper:
            def __init__(self, page, per_page, total, items):
                self.page = page
                self.per_page = per_page
                self.total = total
                self.items = items
                self.pages = (total + per_page - 1) // per_page if total > 0 else 1
                self.has_prev = page > 1
                self.has_next = page < self.pages
                self.prev_num = page - 1 if self.has_prev else None
                self.next_num = page + 1 if self.has_next else None
            
            def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
                last = self.pages
                for num in range(1, last + 1):
                    if num <= left_edge or \
                       (num > self.page - left_current - 1 and num < self.page + right_current) or \
                       num > last - right_edge:
                        yield num
                    elif num == self.page - left_current - 1 or num == self.page + right_current:
                        yield None
        
        attendance_records = PaginationHelper(page, per_page, total, attendance_items)
        
        # Add user names to attendance records
        for record in attendance_records.items:
            record.user_name = get_user_display_name(session, record.user_id)
            user = session.query(User).filter_by(discord_id=record.user_id).first()
            record.employee_code = user.employee_id if user else 'N/A'
            record.is_empty = False  # Mark as actual record
        
        # Get today's attendance record for current user
        today_attendance = None
        can_checkin_checkout = False
        
        if current_user.discord_id:
            today_attendance = session.query(Attendance).filter_by(
                user_id=current_user.discord_id,
                date=get_ist_now().date()
            ).first()
            
            from models.database import can_user_checkin_checkout
            can_checkin_checkout = can_user_checkin_checkout(session, current_user.discord_id)
        
        # Get all users for HR manual attendance management
        all_users = []
        if current_user.role in ['admin', 'hr', 'management']:
            all_users = session.query(User).filter_by(is_active=True).order_by(User.name).all()
        
        return render_template('attendance.html',
                             attendance_records=attendance_records,
                             today_attendance=today_attendance,
                             all_users=all_users,
                             can_checkin_checkout=can_checkin_checkout,
                             search_query=search_query,
                             date_from=date_from,
                             date_to=date_to,
                             is_range_view=False,
                             stats=None)
    finally:
        session.close()


def render_date_range_view(session, user_id, date_from, date_to, current_user):
    """Show complete date range view with empty records and statistics"""
    try:
        start = datetime.strptime(date_from, '%Y-%m-%d').date()
        end = datetime.strptime(date_to, '%Y-%m-%d').date()
    except ValueError:
        flash('Invalid date format. Please select valid dates.', 'error')
        return redirect(url_for('attendance'))
    
    # Ensure start is before end
    if start > end:
        start, end = end, start
    
    # Limit to reasonable range (90 days)
    if (end - start).days > 90:
        flash('Please select a date range of 90 days or less', 'warning')
        end = start + timedelta(days=89)
    
    # Fetch actual records
    actual_records = session.query(Attendance).filter(
        Attendance.user_id == user_id,
        Attendance.date.between(start, end)
    ).all()
    
    # Create lookup dictionary
    records_dict = {r.date: r for r in actual_records}
    
    # Get user info
    user = session.query(User).filter_by(discord_id=user_id).first()
    user_name = user.name if user else 'Unknown User'
    employee_code = user.employee_id if user else 'N/A'
    
    # Generate complete date range
    complete_records = []
    current = start
    while current <= end:
        if current in records_dict:
            record = records_dict[current]
            record.user_name = user_name
            record.employee_code = employee_code
            record.is_empty = False
            record.is_weekend = current.weekday() >= 5
            complete_records.append(record)
        else:
            # Create empty record for display only
            empty_record = type('EmptyAttendance', (), {
                'id': None,
                'date': current,
                'user_id': user_id,
                'user_name': user_name,
                'employee_code': employee_code,
                'check_in': None,
                'check_out': None,
                'total_hours': None,
                'is_weekend': current.weekday() >= 5,
                'is_empty': True
            })()
            complete_records.append(empty_record)
        
        current += timedelta(days=1)
    
    # Sort by date descending
    complete_records.sort(key=lambda x: x.date, reverse=True)
    
    # Calculate statistics
    total_days = len(complete_records)
    weekend_days = sum(1 for r in complete_records if r.is_weekend)
    working_days = total_days - weekend_days
    
    present_days = sum(1 for r in complete_records if not r.is_empty and not r.is_weekend)
    absent_days = working_days - present_days
    
    complete_attendance = sum(1 for r in complete_records 
                             if not r.is_empty and r.check_in and r.check_out)
    partial_attendance = sum(1 for r in complete_records 
                            if not r.is_empty and r.check_in and not r.check_out)
    
    total_hours = sum(r.total_hours for r in complete_records 
                     if not r.is_empty and r.total_hours)
    avg_hours = total_hours / present_days if present_days > 0 else 0
    
    attendance_percentage = (present_days / working_days * 100) if working_days > 0 else 0
    
    stats = {
        'total_days': total_days,
        'working_days': working_days,
        'weekend_days': weekend_days,
        'present_days': present_days,
        'absent_days': absent_days,
        'complete_attendance': complete_attendance,
        'partial_attendance': partial_attendance,
        'total_hours': total_hours,
        'avg_hours': avg_hours,
        'attendance_percentage': attendance_percentage
    }
    
    # Create simple pagination (no actual pagination for range view)
    class SimplePagination:
        def __init__(self, items):
            self.items = items
            self.total = len(items)
            self.pages = 1
            self.page = 1
            self.per_page = len(items)
            self.has_prev = False
            self.has_next = False
        
        def iter_pages(self):
            return []
    
    # Get today's attendance
    today_attendance = session.query(Attendance).filter_by(
        user_id=user_id,
        date=get_ist_now().date()
    ).first()
    
    from models.database import can_user_checkin_checkout
    can_checkin_checkout = can_user_checkin_checkout(session, user_id)
    
    # Get all users for HR manual attendance management
    all_users = []
    if current_user.role in ['admin', 'hr', 'management']:
        all_users = session.query(User).filter_by(is_active=True).order_by(User.name).all()
    
    return render_template('attendance.html',
                         attendance_records=SimplePagination(complete_records),
                         today_attendance=today_attendance,
                         all_users=all_users,
                         can_checkin_checkout=can_checkin_checkout,
                         search_query='',
                         date_from=date_from,
                         date_to=date_to,
                         is_range_view=True,
                         stats=stats,
                         viewed_user_name=user_name)
        
@app.route('/api/attendance/checkin', methods=['POST'])
@login_required
@require_permission('attendance.checkin')
def api_checkin():
    """API endpoint for employee clock in"""
    session = get_db_session()
    try:
        # Check if user has permission to check-in
        from models.database import can_user_checkin_checkout
        if not can_user_checkin_checkout(session, current_user.discord_id):
            return jsonify({
                'success': False,
                'error': 'You do not have permission to check-in. Check-in is only available for WFH-approved employees or through ZKTeco machine at office.'
            }), 403
        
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
        
        # Send notifications to admin/HR about check-in
        try:
            admin_users = session.query(User).filter(
                User.role.in_(['admin']),
                User.is_active == True
            ).all()
            
            user_name = get_user_display_name(session, current_user.discord_id)
            
            for admin in admin_users:
                if admin.discord_id:
                    # Create web notification
                    from models.database import create_web_notification
                    create_web_notification(
                        session=session,
                        user_id=admin.discord_id,
                        title=f"Employee Check-in: {user_name}",
                        message=f"{user_name} checked in at {format_ist_time(current_time)}",
                        notification_type='attendance',
                        priority='low',
                        icon='🟢',
                        color='green',
                        action_url='/attendance/daily',
                        action_text='View Attendance'
                    )
                    
                    # Send Discord notification
                    from utils.discord_messaging import send_discord_notification
                    send_discord_notification(
                        user_id=admin.discord_id,
                        message_type='attendance_checkin',
                        title='Employee Check-in',
                        description=f"📍 **{user_name}** checked in at **{format_ist_time(current_time)}**",
                        embed_data={
                            'color': 0x28a745,
                            'fields': [
                                {'name': 'Employee', 'value': user_name, 'inline': True},
                                {'name': 'Time', 'value': format_ist_time(current_time), 'inline': True}
                            ]
                        },
                        priority='low'
                    )
            
            session.commit()
        except Exception as e:
            logger.error(f"Error sending check-in notifications: {e}")
        
        # Get updated status to return
        updated_status = {
            'has_checked_in': True,
            'has_checked_out': False,
            'check_in_time': format_ist_time(current_time),
            'check_out_time': None,
            'total_hours': '0.0h'
        }
        
        return jsonify({
            'success': True,
            'message': f'Successfully checked in at {format_ist_time(current_time)}',
            'check_in_time': format_ist_time(current_time),
            'status': updated_status
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error in check-in: {e}")
        return jsonify({'success': False, 'error': 'Failed to record check-in'}), 500
    finally:
        session.close()

@app.route('/api/attendance/checkout', methods=['POST'])
@login_required
@require_permission('attendance.checkout')
def api_checkout():
    """API endpoint for employee clock out"""
    session = get_db_session()
    try:
        # Check if user has permission to check-out
        from models.database import can_user_checkin_checkout
        if not can_user_checkin_checkout(session, current_user.discord_id):
            return jsonify({
                'success': False,
                'error': 'You do not have permission to check-out. Check-out is only available for WFH-approved employees or through ZKTeco machine at office.'
            }), 403
        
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
        
        # Send notifications to admin/HR about check-out
        try:
            admin_users = session.query(User).filter(
                User.role.in_(['admin']),
                User.is_active == True
            ).all()
            
            user_name = get_user_display_name(session, current_user.discord_id)
            
            for admin in admin_users:
                if admin.discord_id:
                    # Create web notification
                    from models.database import create_web_notification
                    create_web_notification(
                        session=session,
                        user_id=admin.discord_id,
                        title=f"Employee Check-out: {user_name}",
                        message=f"{user_name} checked out at {format_ist_time(current_time)} (Total: {attendance.total_hours:.1f}h)",
                        notification_type='attendance',
                        priority='low',
                        icon='🔴',
                        color='orange',
                        action_url='/attendance/daily',
                        action_text='View Attendance'
                    )
                    
                    # Send Discord notification
                    from utils.discord_messaging import send_discord_notification
                    send_discord_notification(
                        user_id=admin.discord_id,
                        message_type='attendance_checkout',
                        title='Employee Check-out',
                        description=f"🏁 **{user_name}** checked out at **{format_ist_time(current_time)}**",
                        embed_data={
                            'color': 0xffc107,
                            'fields': [
                                {'name': 'Employee', 'value': user_name, 'inline': True},
                                {'name': 'Check-out Time', 'value': format_ist_time(current_time), 'inline': True},
                                {'name': 'Total Hours', 'value': f'{attendance.total_hours:.1f}h', 'inline': True}
                            ]
                        },
                        priority='low'
                    )
            
            session.commit()
        except Exception as e:
            logger.error(f"Error sending check-out notifications: {e}")
        
        # Get updated status to return
        updated_status = {
            'has_checked_in': True,
            'has_checked_out': True,
            'check_in_time': format_ist_time(attendance.check_in),
            'check_out_time': format_ist_time(current_time),
            'total_hours': f'{attendance.total_hours:.1f}h'
        }
        
        return jsonify({
            'success': True,
            'message': f'Successfully checked out at {format_ist_time(current_time)}',
            'check_out_time': format_ist_time(current_time),
            'total_hours': f'{attendance.total_hours:.1f}h',
            'status': updated_status
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error in check-out: {e}")
        return jsonify({'success': False, 'error': 'Failed to record check-out'}), 500
    finally:
        session.close()

@app.route('/api/attendance/manual', methods=['POST'])
@login_required
@require_permission('attendance.manual')
def api_manual_attendance():
    """API endpoint for HR to manually add/edit attendance records"""
    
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
@require_permission('attendance.status')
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

# Daily Attendance Monitoring
@app.route('/attendance/daily')
@login_required
@require_permission('attendance.view')
def daily_attendance():
    """Show today's attendance - employees who checked in today with timings"""
    session = get_db_session()
    try:
        today = get_ist_now().date()
        
        # Get today's attendance records
        today_attendance = session.query(Attendance).filter(
            Attendance.date == today
        ).order_by(Attendance.check_in.desc()).all()
        
        # Add user information to each record
        attendance_data = []
        for record in today_attendance:
            user_info = session.query(User).filter_by(discord_id=record.user_id).first()
            if user_info:
                attendance_data.append({
                    'record': record,
                    'user': user_info,
                    'user_name': user_info.name or get_user_display_name(session, record.user_id),
                    'department': user_info.department or 'N/A',
                    'check_in_time': format_ist_time(record.check_in) if record.check_in else None,
                    'check_out_time': format_ist_time(record.check_out) if record.check_out else None,
                    'total_hours': f'{record.total_hours:.1f}h' if record.total_hours else '0.0h',
                    'status': 'checked_out' if record.check_out else 'checked_in'
                })
        
        # Statistics
        total_checked_in = len(attendance_data)
        total_checked_out = len([a for a in attendance_data if a['status'] == 'checked_out'])
        still_in_office = total_checked_in - total_checked_out
        
        stats = {
            'total_checked_in': total_checked_in,
            'total_checked_out': total_checked_out,
            'still_in_office': still_in_office,
            'date': today.strftime('%A, %B %d, %Y')
        }
        
        return render_template('daily_attendance.html', 
                             attendance_data=attendance_data,
                             stats=stats,
                             today=today)
    finally:
        session.close()

# WFH Management Routes
@app.route('/wfh/assign')
@login_required
@require_permission('wfh.assign')
def wfh_assign():
    """Show WFH assignment form for admin"""
    session = get_db_session()
    try:
        # Get all active employees
        employees = session.query(User).filter_by(is_active=True).order_by(User.name).all()
        
        # Get pending WFH requests
        pending_requests = session.query(WFHRequest).filter_by(status='pending').order_by(WFHRequest.created_at.desc()).all()
        
        # Add user names to requests
        for request in pending_requests:
            request.user_name = get_user_display_name(session, request.user_id)
        
        return render_template('wfh_assign.html', 
                             employees=employees,
                             pending_requests=pending_requests)
    finally:
        session.close()

@app.route('/api/wfh/assign', methods=['POST'])
@login_required
@require_permission('wfh.assign')
def api_wfh_assign():
    """API endpoint to assign WFH permission to employee"""
    session = get_db_session()
    try:
        data = request.get_json()
        employee_id = data.get('employee_id')  # Discord ID
        wfh_type = data.get('wfh_type', 'temporary')  # temporary or permanent
        reason = data.get('reason', '')
        start_date = data.get('start_date')
        end_date = data.get('end_date')
        
        if not employee_id or not reason:
            return jsonify({'success': False, 'error': 'Employee and reason are required'}), 400
        
        # Check if employee exists
        employee = session.query(User).filter_by(discord_id=employee_id).first()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        # Parse dates for temporary WFH
        start_date_obj = None
        end_date_obj = None
        if wfh_type == 'temporary':
            if not start_date or not end_date:
                return jsonify({'success': False, 'error': 'Start and end dates are required for temporary WFH'}), 400
            
            try:
                from datetime import datetime
                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
                
                if end_date_obj < start_date_obj:
                    return jsonify({'success': False, 'error': 'End date cannot be before start date'}), 400
            except ValueError:
                return jsonify({'success': False, 'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
        
        # Create WFH request and auto-approve it
        from models.database import create_wfh_request, approve_wfh_request
        wfh_request = create_wfh_request(
            session, 
            employee_id, 
            reason, 
            wfh_type, 
            start_date_obj, 
            end_date_obj
        )
        session.commit()
        
        # Auto-approve the request
        approve_success = approve_wfh_request(session, wfh_request.id, current_user.discord_id)
        
        if approve_success:
            # Send notifications
            try:
                # Notify employee
                from models.database import create_web_notification
                create_web_notification(
                    session=session,
                    user_id=employee_id,
                    title="WFH Permission Granted",
                    message=f"You have been granted {wfh_type} WFH permission by {current_user.name}. Reason: {reason}",
                    notification_type='system',
                    priority='high',
                    icon='🏠',
                    color='green',
                    action_url='/attendance',
                    action_text='View Attendance'
                )
                
                # Send Discord notification
                from utils.discord_messaging import send_discord_notification
                send_discord_notification(
                    user_id=employee_id,
                    message_type='wfh_approved',
                    title='WFH Permission Granted',
                    description=f"🏠 You have been granted **{wfh_type} WFH permission** by **{current_user.name}**\n\n**Reason:** {reason}",
                    embed_data={
                        'color': 0x28a745,
                        'fields': [
                            {'name': 'Type', 'value': wfh_type.title(), 'inline': True},
                            {'name': 'Approved By', 'value': current_user.name, 'inline': True}
                        ] + ([
                            # {'name': 'Valid From', 'value': start_date, 'inline': True},
                            # {'name': 'Valid Until', 'value': end_date, 'inline': True}
                        ] if wfh_type == 'temporary' else [])
                    },
                    priority='high'
                )
                
                session.commit()
            except Exception as e:
                logger.error(f"Error sending WFH assignment notifications: {e}")
            
            return jsonify({
                'success': True,
                'message': f'WFH permission granted to {employee.name}',
                'employee_name': employee.name,
                'wfh_type': wfh_type
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to approve WFH request'}), 500
            
    except Exception as e:
        session.rollback()
        logger.error(f"Error assigning WFH: {e}")
        return jsonify({'success': False, 'error': 'Failed to assign WFH permission'}), 500
    finally:
        session.close()

@app.route('/api/wfh/revoke', methods=['POST'])
@login_required
@require_permission('wfh.revoke')
def api_wfh_revoke():
    """API endpoint to revoke WFH permission"""
    session = get_db_session()
    try:
        data = request.get_json()
        employee_id = data.get('employee_id')
        
        if not employee_id:
            return jsonify({'success': False, 'error': 'Employee ID is required'}), 400
        
        employee = session.query(User).filter_by(discord_id=employee_id).first()
        if not employee:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        # Revoke WFH permission
        from models.database import revoke_wfh_permission
        success = revoke_wfh_permission(session, employee_id, current_user.discord_id)
        
        if success:
            # Send notification to employee
            try:
                from models.database import create_web_notification
                create_web_notification(
                    session=session,
                    user_id=employee_id,
                    title="WFH Permission Revoked",
                    message=f"Your WFH permission has been revoked by {current_user.name}.",
                    notification_type='system',
                    priority='high',
                    icon='🏢',
                    color='red'
                )
                
                from utils.discord_messaging import send_discord_notification
                send_discord_notification(
                    user_id=employee_id,
                    message_type='wfh_revoked',
                    title='WFH Permission Revoked',
                    description=f"🏢 Your WFH permission has been revoked by **{current_user.name}**",
                    embed_data={'color': 0xdc3545},
                    priority='high'
                )
                
                session.commit()
            except Exception as e:
                logger.error(f"Error sending WFH revocation notifications: {e}")
            
            return jsonify({
                'success': True,
                'message': f'WFH permission revoked for {employee.name}'
            })
        else:
            return jsonify({'success': False, 'error': 'Failed to revoke WFH permission'}), 500
            
    except Exception as e:
        session.rollback()
        logger.error(f"Error revoking WFH: {e}")
        return jsonify({'success': False, 'error': 'Failed to revoke WFH permission'}), 500
    finally:
        session.close()

@app.route('/api/wfh/current', methods=['GET'])
@login_required
@require_permission('wfh.current')
def api_current_wfh_employees():
    """API endpoint to get current WFH employees"""
    session = get_db_session()
    try:
        # Get users with active WFH permissions
        current_wfh_users = session.query(User).filter(
            User.wfh_allowed == True,
            User.is_active == True
        ).all()
        
        wfh_employees = []
        for user in current_wfh_users:
            # Check if WFH is still valid (for temporary permissions)
            is_valid = True
            if user.wfh_valid_until:
                try:
                    # Handle both timezone-aware and timezone-naive datetimes
                    current_time = get_ist_now()
                    if user.wfh_valid_until.tzinfo is None:
                        # If stored datetime is naive, assume it's in IST
                        from utils.timezone import IST
                        wfh_expiry = IST.localize(user.wfh_valid_until)
                    else:
                        wfh_expiry = user.wfh_valid_until
                    
                    is_valid = current_time <= wfh_expiry
                except Exception as e:
                    logger.error(f"Error comparing WFH expiry dates for user {user.discord_id}: {e}")
                    # If there's an error, assume it's valid to avoid breaking functionality
                    is_valid = True
            
            if is_valid:
                wfh_employees.append({
                    'id': user.discord_id,
                    'name': user.name,
                    'department': user.department or 'N/A',
                    'employee_id': user.employee_id or 'N/A',
                    'wfh_type': 'temporary' if user.wfh_valid_until else 'permanent',
                    'wfh_reason': user.wfh_reason or 'No reason provided',
                    'wfh_approved_by': get_user_display_name(session, user.wfh_approved_by) if user.wfh_approved_by else 'System',
                    'wfh_approved_at': user.wfh_approved_at.strftime('%Y-%m-%d %H:%M') if user.wfh_approved_at else 'N/A',
                    'wfh_valid_until': user.wfh_valid_until.strftime('%Y-%m-%d') if user.wfh_valid_until else 'Permanent'
                })
        
        return jsonify({
            'success': True,
            'employees': wfh_employees,
            'total_count': len(wfh_employees)
        })
        
    except Exception as e:
        logger.error(f"Error fetching current WFH employees: {e}")
        return jsonify({'success': False, 'error': 'Failed to fetch WFH employees'}), 500
    finally:
        session.close()

# Payroll
@app.route('/payroll')
@login_required
@require_permission('payroll')
def payroll():
    
    session = get_db_session()
    try:
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 20 
        search = request.args.get('search', '', type=str).strip()
        month_filter = request.args.get('month', '', type=str)
        year_filter = request.args.get('year', '', type=str)
        status_filter = request.args.get('status', '', type=str)
        
        # Build query for salary slips as payroll records
        from models.database import SalarySlip
        from sqlalchemy import or_
        
        # Join with User table handling both discord_id and regular user_id
        query = session.query(SalarySlip).join(
            User,
            or_(
                and_(SalarySlip.user_id == User.discord_id, SalarySlip.is_discord_id == True),
                and_(SalarySlip.user_id == User.id.cast(String), SalarySlip.is_discord_id == False)
            )
        )
        
        
        if search:
            query = query.filter(User.name.ilike(f'%{search}%'))
        
        if month_filter:
            query = query.filter(SalarySlip.pay_period_month == int(month_filter))
        
        if year_filter:
            query = query.filter(SalarySlip.pay_period_year == int(year_filter))
        
        if status_filter:
            if status_filter == 'pending':
                query = query.filter(SalarySlip.status.in_(['generated', None]))
            else:
                query = query.filter(SalarySlip.status == status_filter)
        
        query = query.order_by(SalarySlip.created_at.desc())
        
        total_records = query.count()
        total_pages = (total_records + per_page - 1) // per_page 
        offset = (page - 1) * per_page
        
        salary_slips = query.offset(offset).limit(per_page).all()
        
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
                return self.salary_slip.pay_date if self.salary_slip else None
        
        payroll_records = []
        for slip in salary_slips:
            payroll_records.append(PayrollRecord(slip))
        
        pagination = {
            'page': page,
            'per_page': per_page,
            'total': total_records,
            'total_pages': total_pages,
            'has_prev': page > 1,
            'has_next': page < total_pages,
            'prev_num': page - 1 if page > 1 else None,
            'next_num': page + 1 if page < total_pages else None
        }
        
        all_records_query = session.query(SalarySlip).join(User, SalarySlip.user_id == User.discord_id)
        all_salary_slips = all_records_query.all()
        all_payroll_records = [PayrollRecord(slip) for slip in all_salary_slips]
        
        return render_template('payroll.html', 
                             payroll_records=payroll_records,
                             all_payroll_records=all_payroll_records,
                             pagination=pagination,
                             current_search=search,
                             current_month_filter=month_filter,
                             current_year_filter=year_filter,
                             current_status_filter=status_filter)
    finally:
        session.close()

@app.route('/api/employee-payroll-details/<user_id>')
@login_required
@require_permission('payroll.employee_details')
def get_employee_payroll_details(user_id):

    session = get_db_session()
    try:
        user = session.query(User).filter_by(discord_id=user_id).first()
        if not user:
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        latest_payroll = session.query(Payroll).filter_by(user_id=str(user_id)).order_by(Payroll.created_at.desc()).first()
        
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
@require_permission('payroll.save')
def save_payroll():    
    data = request.get_json()
    user_id = data.get('user_id')
    month = data.get('month')
    year = data.get('year')
    
    if not all([user_id, month, year]):
        return jsonify({'success': False, 'error': 'Missing required fields'}), 400
    
    session = get_db_session()
    try:
        existing_payroll = session.query(Payroll).filter_by(
            user_id=user_id,
            month=month,
            year=year
        ).first()
        
        if existing_payroll:
            payroll = existing_payroll
        else:
            payroll = Payroll(
                user_id=user_id,
                month=month,
                year=year
            )
            session.add(payroll)
        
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
        payroll.paid_days = float(data.get('paid_days', 30))
        payroll.lop_days = float(data.get('lop_days', 0))
        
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
@require_permission('payroll.update_status')
def update_payroll_status(salary_slip_id):
    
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
        
        salary_slip.status = new_status
        
        earnings_data = salary_slip.get_earnings_data()
        if not isinstance(earnings_data, dict):
            earnings_data = {}
        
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
@require_permission('salary_slip')
def salary_slip():
    """Show user's salary slip history"""
    session = get_db_session()
    try:
        # Get all salary slips for the current user
        lookup_id = current_user.discord_id if current_user.discord_id else str(current_user.id)
        is_discord_id = current_user.discord_id is not None
        
        user_salary_slips = session.query(SalarySlip).filter_by(
            user_id=lookup_id,
            is_discord_id=is_discord_id
        ).order_by(SalarySlip.pay_period_year.desc(), SalarySlip.pay_period_month.desc()).all()
        
        # If user has no salary slips, show a message
        if not user_salary_slips:
            flash('No salary slips found. Please contact HR if you believe this is an error.', 'info')
            return redirect(url_for('dashboard'))
        
        return render_template('salary_slip_history.html', salary_slips=user_salary_slips)
    finally:
        session.close()

# Salary Slip Generator Routes
@app.route('/salary-slip-generator')
@login_required
@require_permission('salary_slip.generator')
def salary_slip_generator():
    """Main salary slip generator page for HR"""
    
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
                company_name='Motion Modexys Private limited',
                company_address='2nd Floor Shraddhanath Complex , New Lohamandi, Harmada, Jaipur, Rajasthan 302017 India',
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
@require_permission('salary_slip.employee_details')
def get_employee_salary_details(user_id):
    """Get employee salary details for editing"""
    
    session = get_db_session()
    try:
        # First, try to find user by discord_id, then by actual user_id
        user = session.query(User).filter_by(discord_id=user_id).first()
        
        if not user:
            # Try to find by actual user ID if discord_id lookup failed
            try:
                user_id_int = int(user_id)
                user = session.query(User).filter_by(id=user_id_int).first()
            except ValueError:
                user = None
        
        if not user:
            logger.warning(f"User not found for identifier: {user_id}")
            return jsonify({'success': False, 'error': 'Employee not found'}), 404
        
        # Query salary details checking both ID types (matching save logic)
        # Check both discord_id and user.id to handle all cases
        filter_conditions = []
        if user.discord_id:
            filter_conditions.append(
                and_(
                    EmployeeSalaryDetails.user_id == user.discord_id,
                    EmployeeSalaryDetails.is_discord_id.is_(True)
                )
            )
        filter_conditions.append(
            and_(
                EmployeeSalaryDetails.user_id == str(user.id),
                EmployeeSalaryDetails.is_discord_id.is_(False)
            )
        )
        salary_details = session.query(EmployeeSalaryDetails).filter(
            or_(*filter_conditions)
        ).first()
        
        # Get the last entered attendance values for this employee
        from datetime import datetime
        slip_filter_conditions = []
        if user.discord_id:
            slip_filter_conditions.append(
                and_(
                    SalarySlip.user_id == user.discord_id,
                    SalarySlip.is_discord_id.is_(True)
                )
            )
        slip_filter_conditions.append(
            and_(
                SalarySlip.user_id == str(user.id),
                SalarySlip.is_discord_id.is_(False)
            )
        )
        latest_slip = session.query(SalarySlip).filter(
            or_(*slip_filter_conditions)
        ).order_by(SalarySlip.created_at.desc()).first()
        
        # Use last entered values or defaults
        if latest_slip:
            paid_days = latest_slip.paid_days
            lop_days = latest_slip.lop_days
        else:
            # Default values for new employees
            paid_days = 30
            lop_days = 0
        
        # Prepare employee data - fallback to users table data
        employee_data = {
            'name': user.name or '',
            'employee_id': user.employee_id or f'MM{user.id:04d}',
            'email': user.email or '',
            'department': user.department or '',
            'designation': user.designation if hasattr(user, 'designation') else '',
            'join_date': user.join_date.isoformat() if user.join_date else None,
            'pan_number': user.pan_number if hasattr(user, 'pan_number') else ''
        }
        
        # If salary details exist, override with specific data
        if salary_details:
            if salary_details.employee_id:
                employee_data['employee_id'] = salary_details.employee_id
            if salary_details.designation:
                employee_data['designation'] = salary_details.designation
        
        # Prepare bank details - from salary_details if available, otherwise from users table
        bank_details = {
            'bank_name': '',
            'bank_account_number': '',
            'ifsc_code': '',
            'micr_code': ''
        }
        
        if salary_details:
            bank_details = {
                'bank_name': salary_details.bank_name or '',
                'bank_account_number': salary_details.bank_account_number or '',
                'ifsc_code': salary_details.ifsc_code or '',
                'micr_code': salary_details.micr_code or ''
            }
        else:
            # Fallback to users table bank details if available
            if hasattr(user, 'bank_name'):
                bank_details['bank_name'] = user.bank_name or ''
            if hasattr(user, 'bank_account_number'):
                bank_details['bank_account_number'] = user.bank_account_number or ''
            if hasattr(user, 'ifsc_code'):
                bank_details['ifsc_code'] = user.ifsc_code or ''
            if hasattr(user, 'micr_code'):
                bank_details['micr_code'] = user.micr_code or ''
        
        # Prepare earnings and deductions data
        if salary_details:
            earnings_data = salary_details.get_earnings_data()
            deductions_data = salary_details.get_deductions_data()
        else:
            # Default structure if no salary details exist
            earnings_data = {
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
            deductions_data = {
                'provident_fund': 0.0,
                'esi': 0.0,
                'income_tax': 0.0,
                'tds': 0.0,
                'professional_tax': 0.0,
                'loan_deduction': 0.0,
                'other_deductions': 0.0
            }
        
        # Return comprehensive employee data
        return jsonify({
            'success': True,
            'employee': employee_data,
            'bank_details': bank_details,
            'earnings': earnings_data,
            'deductions': deductions_data,
            'attendance': {
                'paid_days': paid_days,
                'lop_days': lop_days
            }
        })
        
    except Exception as e:
        logger.error(f"Error fetching employee salary details for user {user_id}: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        return jsonify({'success': False, 'error': 'Failed to fetch employee details'}), 500
    finally:
        session.close()

@app.route('/api/company-template')
@login_required
@require_permission('salary_slip.company_template')
def get_company_template():
    """Get current company template data"""
    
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
@require_permission('salary_slip.save_template')
def save_company_template():
    """Save or update company template data"""
    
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
@require_permission('salary_slip.save_details')
def save_employee_salary_details():
    """Save employee salary details"""
    
    data = request.get_json()
    user_id = data.get('user_id')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID is required'}), 400
    
    session = get_db_session()
    try:
        # Get or create employee salary details
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Get user for department updates
        user = session.query(User).filter_by(discord_id=user_id).first()
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # Update employee details
        employee_data = data.get('employee', {})
        salary_details.employee_id = employee_data.get('employee_id')
        salary_details.designation = employee_data.get('designation')
        
        # Update department on user object (not salary_details)
        if employee_data.get('department'):
            user.department = employee_data.get('department')
        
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
@require_permission('salary_slip.generate')
def generate_salary_slip():
    """Generate salary slip from dynamic form data"""
    
    data = request.get_json()
    user_id = data.get('user_id')
    pay_period_month = int(data.get('pay_period_month', 0))
    pay_period_year = int(data.get('pay_period_year', 0))
    
    if not all([user_id, pay_period_month, pay_period_year]):
        return jsonify({'success': False, 'message': 'Missing required fields'}), 400
    
    session = get_db_session()
    try:
        from datetime import datetime, date
        
        # First, try to find user by discord_id, then by actual user_id
        user = session.query(User).filter_by(discord_id=str(user_id)).first()
        is_discord_id = True
        
        if user is None:
            # Try to find by actual user ID if discord_id lookup failed
            try:
                user_id_int = int(user_id)
                user = session.query(User).filter_by(id=user_id_int).first()
                is_discord_id = False
            except ValueError:
                user = None
        
        if user and user.discord_id:
            is_discord_id = True
        elif user and not user.discord_id:
            is_discord_id = False
        
        
        if user is None:
            return jsonify({'success': False, 'message': 'User not found'}), 404
        
        # For salary details lookup, use the appropriate identifier
        lookup_id = user.discord_id if user.discord_id else str(user.id)
        
        # Get or create employee salary details first
        salary_details = get_or_create_employee_salary_details(session, user_id)
        
        # Update employee details from form data
        salary_details.employee_id = data.get('employee_id', salary_details.employee_id)
        salary_details.designation = data.get('designation', salary_details.designation)
        
        # Update department on user object (not salary_details)
        if data.get('department'):
            user.department = data.get('department')
        
        # Bank details
        salary_details.bank_name = data.get('bank_name', salary_details.bank_name)
        salary_details.bank_account_number = data.get('bank_account_number', salary_details.bank_account_number)
        salary_details.ifsc_code = data.get('ifsc_code', salary_details.ifsc_code)
        salary_details.micr_code = data.get('micr_code', salary_details.micr_code)
        
        # Dynamically collect ALL earnings and deductions fields from form data
        # This includes both predefined and custom fields added by users
        
        # Known earnings fields
        known_earnings = [
            'basic_salary', 'house_rent_allowance', 'conveyance_allowance', 
            'medical_allowance', 'special_allowance', 'other_allowances', 
            'bonus', 'arrear', 'incentive'
        ]
        
        # Known deductions fields  
        known_deductions = [
            'provident_fund', 'esi', 'income_tax', 'tds', 
            'professional_tax', 'loan_deduction', 'other_deductions'
        ]
        
        # System fields to exclude
        system_fields = [
            'user_id', 'pay_period_month', 'pay_period_year', 'company_name', 
            'company_address', 'bank_name', 'bank_account_number', 'ifsc_code', 
            'micr_code', 'paid_days', 'lop_days', 'name', 'employee_id', 
            'department', 'designation'
        ]
        
        earnings_data = {}
        deductions_data = {}
        
        # Process all fields from form data
        for field_name, value in data.items():
            if field_name in system_fields:
                continue  # Skip system fields
                
            try:
                float_value = float(value) if value else 0.0
            except (ValueError, TypeError):
                continue  # Skip non-numeric values
            
            # Categorize fields
            if field_name in known_earnings:
                earnings_data[field_name] = float_value
            elif field_name in known_deductions:
                deductions_data[field_name] = float_value
            else:
                # This is a custom field - determine category based on naming convention
                # If field name contains common deduction keywords, treat as deduction
                deduction_keywords = ['deduction', 'tax', 'fund', 'loan', 'insurance', 'esi', 'pf']
                if any(keyword in field_name.lower() for keyword in deduction_keywords):
                    deductions_data[field_name] = float_value
                else:
                    # Default to earnings for other custom fields
                    earnings_data[field_name] = float_value
        
        salary_details.set_earnings_data(earnings_data)
        salary_details.set_deductions_data(deductions_data)
        
        # Calculate totals
        salary_details.calculate_totals()
        
        # Check if salary slip already exists for this period
        existing_slip = session.query(SalarySlip).filter_by(
            user_id=lookup_id,
            is_discord_id=is_discord_id,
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
                user_id=lookup_id,
                employee_salary_details_id=salary_details.id,
                pay_period_month=pay_period_month,
                pay_period_year=pay_period_year,
                pay_date=date.today(),
                generated_by=current_user.discord_id or str(current_user.id),
                is_discord_id=is_discord_id
            )
            session.add(salary_slip)
        
        # Update attendance details
        salary_slip.paid_days = float(data.get('paid_days', 30))
        salary_slip.lop_days = float(data.get('lop_days', 0))
        
        # Store salary data as JSON snapshots (flexible and future-proof)
        import json
        
        # Include order information in the snapshots
        earnings_with_order = {
            'data': earnings_data,
            'order': data.get('earnings_order', [])
        }
        deductions_with_order = {
            'data': deductions_data,
            'order': data.get('deductions_order', [])
        }
        
        salary_slip.earnings_snapshot = json.dumps(earnings_with_order)
        salary_slip.deductions_snapshot = json.dumps(deductions_with_order)
        
        # Copy calculated totals
        salary_slip.gross_earnings = salary_details.gross_earnings
        salary_slip.total_deductions = salary_details.total_deductions
        salary_slip.net_salary = salary_details.net_salary
        
        session.commit()
        
        # Create notifications for salary slip generation
        try:
            # Get employee name for notification
            employee_name = user.name if user else f"Employee {user_id}"
            
            # Notify the employee about their salary slip
            create_web_notification(
                session=session,
                user_id=lookup_id,
                title=f"Salary Slip Generated",
                message=f"Your salary slip for {pay_period_month}/{pay_period_year} has been generated. Net Salary: ₹{salary_slip.net_salary:,.2f}",
                notification_type='payroll',
                priority='normal',
                icon='💰',
                color='green',
                action_url=f'/salary-slip/view/{salary_slip.id}',
                action_text='View Salary Slip',
                related_id=str(salary_slip.id)
            )
            
            # Notify HR admins about salary slip generation
            hr_admins = session.query(User).filter(
                User.role.in_(['admin', 'hr']),
                User.is_active == True
            ).all()
            
            for hr_admin in hr_admins:
                # Skip if HR admin generated their own salary slip
                hr_admin_id = hr_admin.discord_id if hr_admin.discord_id else str(hr_admin.id)
                if hr_admin_id != lookup_id:
                    create_web_notification(
                        session=session,
                        user_id=hr_admin_id,
                        title=f"Salary Slip Generated: {employee_name}",
                        message=f"Salary slip for {employee_name} ({pay_period_month}/{pay_period_year}) has been generated by {current_user.name}. Net Salary: ₹{salary_slip.net_salary:,.2f}",
                        notification_type='payroll',
                        priority='normal',
                        icon='📊',
                        color='blue',
                        action_url=f'/salary-slip/view/{salary_slip.id}',
                        action_text='Review Slip',
                        related_id=str(salary_slip.id)
                    )
                    
                    # Send Discord notification to HR admin
                    try:
                        from utils.discord_messaging import send_discord_notification
                        
                        message_data = {
                            'title': '📊 Salary Slip Generated',
                            'description': f'A new salary slip has been generated for **{employee_name}**.',
                            'fields': [
                                {'name': '👤 Employee', 'value': employee_name, 'inline': True},
                                {'name': '📅 Period', 'value': f'{pay_period_month}/{pay_period_year}', 'inline': True},
                                {'name': '💰 Net Salary', 'value': f'₹{salary_slip.net_salary:,.2f}', 'inline': True},
                                {'name': '👨‍💼 Generated By', 'value': current_user.name, 'inline': True},
                                {'name': '📋 Status', 'value': 'Ready for Review', 'inline': True}
                            ],
                            'color': 0x3498DB,  # Blue
                            'footer': 'HR Portal • Payroll Management'
                        }
                        
                        send_discord_notification(
                            hr_admin.discord_id,
                            'salary_slip_generated',
                            '📊 Salary Slip Generated',
                            f'Salary slip for {employee_name} is ready',
                            message_data,
                            'normal'
                        )
                    except Exception as e:
                        logger.warning(f"Failed to send Discord notification to HR admin {hr_admin.discord_id}: {e}")
                        
            logger.info(f"Created notifications for salary slip {salary_slip.id} - employee and {len(hr_admins)} HR admins")
        except Exception as e:
            logger.warning(f"Failed to create notifications for salary slip generation: {e}")
        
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
@require_permission('salary_slip.preview')
def preview_salary_slip():
    """Preview salary slip with current form data without saving"""
    
    data = request.get_json()
    user_id = data.get('user_id')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID is required'}), 400
    
    session = get_db_session()
    try:
        from datetime import datetime, date
        
        # First, try to find user by discord_id, then by actual user_id
        user = session.query(User).filter_by(discord_id=str(user_id)).first()
        is_discord_id = True
        
        if user is None:
            # Try to find by actual user ID if discord_id lookup failed
            try:
                user_id_int = int(user_id)
                user = session.query(User).filter_by(id=user_id_int).first()
                is_discord_id = False
            except ValueError:
                user = None
        
        if user is None:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # For salary details lookup, use the appropriate identifier
        lookup_id = user.discord_id if user.discord_id else str(user.id)
        
        # Get or create employee salary details
        salary_details = get_or_create_employee_salary_details(session, lookup_id)
        
        # Process form data for preview (don't save to database)
        preview_data = {
            'employee': {
                'name': user.name,
                'employee_id': data.get('employee_id', f'EMP{user.id:04d}'),
                'email': user.email or '',
                'department': data.get('department', user.department),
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
        
        # Dynamically collect ALL earnings and deductions fields from form data
        # This includes both predefined and custom fields added by users
        
        # Known earnings fields
        known_earnings = [
            'basic_salary', 'house_rent_allowance', 'conveyance_allowance', 
            'medical_allowance', 'special_allowance', 'other_allowances', 
            'bonus', 'arrear', 'incentive'
        ]
        
        # Known deductions fields  
        known_deductions = [
            'provident_fund', 'esi', 'income_tax', 'tds', 
            'professional_tax', 'loan_deduction', 'other_deductions'
        ]
        
        # System fields to exclude
        system_fields = [
            'user_id', 'pay_period_month', 'pay_period_year', 'company_name', 
            'company_address', 'bank_name', 'bank_account_number', 'ifsc_code', 
            'micr_code', 'paid_days', 'lop_days', 'name', 'employee_id', 
            'department', 'designation'
        ]
        
        earnings_data = {}
        deductions_data = {}
        
        # Process all fields from form data
        for field_name, value in data.items():
            if field_name in system_fields:
                continue  # Skip system fields
                
            try:
                float_value = float(value) if value else 0.0
            except (ValueError, TypeError):
                continue  # Skip non-numeric values
            
            # Categorize fields
            if field_name in known_earnings:
                earnings_data[field_name] = float_value
            elif field_name in known_deductions:
                deductions_data[field_name] = float_value
            else:
                # This is a custom field - determine category based on naming convention
                # If field name contains common deduction keywords, treat as deduction
                deduction_keywords = ['deduction', 'tax', 'fund', 'loan', 'insurance', 'esi', 'pf']
                if any(keyword in field_name.lower() for keyword in deduction_keywords):
                    deductions_data[field_name] = float_value
                else:
                    # Default to earnings for other custom fields
                    earnings_data[field_name] = float_value
        
        # Calculate totals
        gross_earnings = sum(earnings_data.values())
        total_deductions = sum(deductions_data.values())
        net_salary = gross_earnings - total_deductions
        
        # Format earnings and deductions for display with order preservation
        earnings_order = data.get('earnings_order', [])
        deductions_order = data.get('deductions_order', [])
        
        # Create ordered earnings breakdown
        earnings_breakdown = {}
        for order_item in earnings_order:
            field_name = order_item.get('field')
            if field_name in earnings_data:
                display_name = field_name.replace('_', ' ').title()
                earnings_breakdown[display_name] = earnings_data[field_name]
        
        # Add any remaining earnings items not in order
        for key, value in earnings_data.items():
            display_name = key.replace('_', ' ').title()
            if display_name not in earnings_breakdown:
                earnings_breakdown[display_name] = value
        
        # Create ordered deductions breakdown
        deductions_breakdown = {}
        for order_item in deductions_order:
            field_name = order_item.get('field')
            if field_name in deductions_data:
                display_name = field_name.replace('_', ' ').title()
                deductions_breakdown[display_name] = deductions_data[field_name]
        
        # Add any remaining deductions items not in order
        for key, value in deductions_data.items():
            display_name = key.replace('_', ' ').title()
            if display_name not in deductions_breakdown:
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
            'amount_in_words': number_to_words(net_salary),
            'user_type': 'discord' if is_discord_id else 'regular'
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
@require_permission('salary_slip.view')
def view_salary_slip(slip_id):
    """View generated salary slip"""
    session = get_db_session()
    try:
        salary_slip = session.query(SalarySlip).filter_by(id=slip_id).first()
        if not salary_slip:
            flash('Salary slip not found.', 'error')
            return redirect(url_for('salary_slip_generator'))
        
        # Additional permission check: employees can only view their own salary slips
        current_user_id = current_user.discord_id if current_user.discord_id else str(current_user.id)
        current_user_is_discord = current_user.discord_id is not None
        
        if current_user.role not in ['admin', 'hr', 'management'] and (
            salary_slip.user_id != current_user_id or 
            salary_slip.is_discord_id != current_user_is_discord
        ):
            flash('You do not have permission to view this salary slip.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get employee details based on is_discord_id flag
        if salary_slip.is_discord_id:
            user = session.query(User).filter_by(discord_id=salary_slip.user_id).first()
        else:
            try:
                user_id_int = int(salary_slip.user_id)
                user = session.query(User).filter_by(id=user_id_int).first()
            except ValueError:
                user = None
        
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
@require_permission('salary_slip.pdf')
def download_salary_slip_pdf(slip_id):
    """Generate and download salary slip as PDF"""
    session = get_db_session()
    try:
        salary_slip = session.query(SalarySlip).filter_by(id=slip_id).first()
        if not salary_slip:
            flash('Salary slip not found.', 'error')
            return redirect(url_for('salary_slip_generator'))
        
        # Check permissions
        current_user_id = current_user.discord_id if current_user.discord_id else str(current_user.id)
        if current_user.role not in ['admin', 'hr', 'management'] and salary_slip.user_id != current_user_id:
            flash('You do not have permission to download this salary slip.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get employee details - handle both discord_id and regular user_id
        user = session.query(User).filter_by(discord_id=salary_slip.user_id).first()
        if not user:
            # Try to find by actual user ID if discord_id lookup failed
            try:
                user_id_int = int(salary_slip.user_id)
                user = session.query(User).filter_by(id=user_id_int).first()
            except ValueError:
                user = None
        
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
@require_permission('projects')
def projects():
    session = get_db_session()
    try:
        projects = session.query(Project).order_by(Project.created_at.desc()).all()
        
        # Add enhanced project data
        for project in projects:
            project.created_by_name = project.get_created_by_name(session)
            project.project_manager_name = project.get_project_manager_name(session)
            project.task_stats = project.get_task_statistics()
            # Calculate progress updates progress_percentage automatically
            project.calculate_progress(session)
        
        return render_template('projects.html', projects=projects)
    finally:
        session.close()

@app.route('/projects/add', methods=['GET', 'POST'])
@login_required
@require_permission('projects.add')
def add_project():
    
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
@require_permission('projects.view')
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
        # Calculate progress updates progress_percentage automatically
        project.calculate_progress(session)
        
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
@require_permission('projects.api')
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
@require_permission('projects.update_status')
def update_project_status(project_id):
    
    data = request.get_json()
    new_status = data.get('status')
    
    if not new_status or new_status not in ['planning', 'active', 'on_hold', 'completed', 'cancelled']:
        return jsonify({'success': False, 'error': 'Invalid status'}), 400
    
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        old_status = project.status
        project.status = new_status
        project.updated_at = get_ist_now()
        session.commit()
        
        # Create notifications for project status changes
        if new_status == 'completed':
            try:
                # Get project manager and team members
                project_members = session.query(ProjectMember).filter_by(project_id=project_id).all()
                member_ids = [member.user_id for member in project_members]
                
                # Get all project stakeholders (members + admins)
                stakeholders = session.query(User).filter(
                    (User.discord_id.in_(member_ids)) | 
                    (User.role.in_(['admin', 'management']))
                ).filter(User.is_active == True).all()
                
                for stakeholder in stakeholders:
                    if stakeholder.discord_id:
                        # Different message for team members vs admins
                        if stakeholder.discord_id in member_ids:
                            title = f"Project Completed: {project.name}"
                            message = f"🎉 Congratulations! The project '{project.name}' has been completed successfully. Great teamwork!"
                            priority = 'normal'
                            icon = '🎉'
                        else:
                            title = f"Project Completed: {project.name}"
                            message = f"Project '{project.name}' has been marked as completed by {current_user.name}. You can review the final deliverables."
                            priority = 'normal' 
                            icon = '✅'
                        
                        create_web_notification(
                            session=session,
                            user_id=stakeholder.discord_id,
                            title=title,
                            message=message,
                            notification_type='project',
                            priority=priority,
                            icon=icon,
                            color='green',
                            action_url=f'/projects/{project_id}/view',
                            action_text='View Project',
                            related_id=str(project_id)
                        )
                        
                        # Send Discord notification
                        try:
                            from utils.discord_messaging import send_discord_notification
                            
                            message_data = {
                                'title': '🎉 Project Completed!',
                                'description': f'**{project.name}** has been completed successfully!',
                                'fields': [
                                    {'name': '🏢 Project', 'value': project.name, 'inline': True},
                                    {'name': '📊 Progress', 'value': f'{project.progress_percentage}%', 'inline': True},
                                    {'name': '✅ Status Updated By', 'value': current_user.name, 'inline': True},
                                    {'name': '📅 Completion Date', 'value': get_ist_now().strftime('%B %d, %Y'), 'inline': True}
                                ],
                                'color': 0x27AE60,  # Green
                                'footer': 'Project Management • Congratulations!'
                            }
                            
                            send_discord_notification(
                                stakeholder.discord_id,
                                'project_completed',
                                '🎉 Project Completed!',
                                f'{project.name} has been completed',
                                message_data,
                                'normal'
                            )
                        except Exception as e:
                            logger.warning(f"Failed to send Discord notification to {stakeholder.discord_id}: {e}")
                            
                logger.info(f"Created completion notifications for {len(stakeholders)} stakeholders for project {project.name}")
            except Exception as e:
                logger.warning(f"Failed to create project completion notifications: {e}")
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

# API endpoints for Discord bot integration
@app.route('/api/tasks', methods=['GET'])
@login_required
@require_permission('tasks.api')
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
@require_permission('tasks.assign')
def assign_task(task_id):
    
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
        
        # Send Discord notification for task assignment
        try:
            from utils.discord_messaging import send_task_assignment_notification
            
            # Get project info for context
            project = session.query(Project).filter_by(id=task.project_id).first()
            project_name = project.name if project else "Unknown Project"
            
            deadline_str = task.deadline.strftime('%B %d, %Y at %I:%M %p') if task.deadline else 'No deadline set'
            
            # Send notification to assignee
            send_task_assignment_notification(
                assigned_to,
                task.title,
                task.description or 'No description provided',
                deadline_str,
                task.priority
            )
            
        except Exception as e:
            logger.warning(f"Failed to send Discord notification for task assignment: {e}")
        
        # Create web notification for task assignment
        try:
            notify_task_assigned(session, assigned_to, task.title, task.id)
        except Exception as e:
            logger.warning(f"Failed to create web notification for task assignment: {e}")
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/tasks/<int:task_id>/status', methods=['POST'])
@login_required
@require_permission('tasks.update_status')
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
        
        old_status = task.status
        task.status = new_status
        task.updated_at = get_ist_now().replace(tzinfo=None)
        session.commit()
        
        # Send Discord notification for task status updates
        try:
            from utils.discord_messaging import send_discord_notification
            
            # Get project info for context
            project = session.query(Project).filter_by(id=task.project_id).first()
            project_name = project.name if project else "Unknown Project"
            
            status_emojis = {
                'pending': '⏳',
                'in_progress': '🔄', 
                'completed': '✅'
            }
            
            status_colors = {
                'pending': 0xF39C12,  # Orange
                'in_progress': 0x3498DB,  # Blue
                'completed': 0x27AE60  # Green
            }
            
            # If task is completed, award points and notify assignee
            if new_status == 'completed' and task.assigned_to:
                # Award points for task completion
                user_points = session.query(UserPoints).filter_by(user_id=task.assigned_to).first()
                if not user_points:
                    user_points = UserPoints(user_id=task.assigned_to, points=0)
                    session.add(user_points)
                
                user_points.points += task.points
                session.commit()
                
                message_data = {
                    'title': f'🎉 Task Completed!',
                    'description': f'Congratulations! You have completed a task and earned **{task.points} points**!',
                    'fields': [
                        {'name': '📋 Task', 'value': task.title, 'inline': False},
                        {'name': '🏢 Project', 'value': project_name, 'inline': True},
                        {'name': '⭐ Points Earned', 'value': str(task.points), 'inline': True},
                        {'name': '💯 Total Points', 'value': str(user_points.points), 'inline': True}
                    ],
                    'color': status_colors['completed'],
                    'footer': 'Great work! Keep it up! 🌟'
                }
                
                send_discord_notification(
                    task.assigned_to,
                    'task_completed',
                    '🎉 Task Completed!',
                    f'You completed: {task.title}',
                    message_data,
                    'high'
                )
                
                # Create web notification for task completion (user)
                create_web_notification(
                    session=session,
                    user_id=task.assigned_to,
                    title=f"Task Completed: {task.title}",
                    message=f"Congratulations! You completed '{task.title}' and earned {task.points} points. Total points: {user_points.points}",
                    notification_type='task',
                    priority='normal',
                    icon='🎉',
                    color='green',
                    action_url='/tasks',
                    action_text='View Tasks',
                    related_id=str(task_id)
                )
                
                # Create admin/manager notifications for task completion
                try:
                    admin_users = session.query(User).filter(
                        User.role.in_(['admin', 'hr', 'management']),
                        User.is_active == True
                    ).all()
                    
                    # Get assignee name for notification
                    assignee = session.query(User).filter_by(discord_id=task.assigned_to).first()
                    assignee_name = assignee.name if assignee else "Unknown User"
                    
                    for admin_user in admin_users:
                        # Skip if admin is the same as the person who completed the task
                        if admin_user.discord_id != task.assigned_to:
                            create_web_notification(
                                session=session,
                                user_id=admin_user.discord_id,
                                title=f"Task Completed: {assignee_name}",
                                message=f"{assignee_name} completed '{task.title}' in project '{project_name}' and earned {task.points} points.",
                                notification_type='task',
                                priority='normal',
                                icon='✅',
                                color='blue',
                                action_url='/tasks',
                                action_text='View Tasks',
                                related_id=str(task_id)
                            )
                            
                            # Send Discord notification to admin
                            admin_message_data = {
                                'title': '✅ Task Completed',
                                'description': f'**{assignee_name}** has completed a task.',
                                'fields': [
                                    {'name': '📋 Task', 'value': task.title, 'inline': False},
                                    {'name': '🏢 Project', 'value': project_name, 'inline': True},
                                    {'name': '👤 Completed By', 'value': assignee_name, 'inline': True},
                                    {'name': '⭐ Points Earned', 'value': str(task.points), 'inline': True}
                                ],
                                'color': 0x27AE60,  # Green
                                'footer': 'Admin Portal • Task Management'
                            }
                            
                            send_discord_notification(
                                admin_user.discord_id,
                                'task_completed_admin',
                                '✅ Task Completed',
                                f'{assignee_name} completed {task.title}',
                                admin_message_data,
                                'normal'
                            )
                            
                    logger.info(f"Created admin notifications for {len(admin_users)} admins about task completion")
                except Exception as e:
                    logger.warning(f"Failed to create admin notifications for task completion: {e}")
            
            # Notify task creator/manager about status change (if different from assignee)
            elif task.created_by and task.created_by != current_user.discord_id:
                message_data = {
                    'title': f'{status_emojis[new_status]} Task Status Updated',
                    'description': f'Task status has been updated from **{old_status.title()}** to **{new_status.title()}**',
                    'fields': [
                        {'name': '📋 Task', 'value': task.title, 'inline': False},
                        {'name': '🏢 Project', 'value': project_name, 'inline': True},
                        {'name': '👤 Updated By', 'value': current_user.name, 'inline': True},
                        {'name': '📊 New Status', 'value': f'{status_emojis[new_status]} {new_status.title()}', 'inline': True}
                    ],
                    'color': status_colors[new_status],
                    'footer': 'HR Portal • Task Management'
                }
                
                send_discord_notification(
                    task.created_by,
                    'task_status_update',
                    f'Task Status Updated: {task.title}',
                    f'Status changed to {new_status}',
                    message_data,
                    'normal'
                )
        
        except Exception as e:
            logger.warning(f"Failed to send Discord notification for task status update: {e}")
        
        return jsonify({'success': True})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/tasks/<int:task_id>', methods=['DELETE'])
@login_required
@require_permission('tasks.delete')
def delete_task(task_id):
    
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
@require_permission('leaves.approve')
def approve_leave(leave_id):
    logger.info(f"Approve leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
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
        
        # Update leave balance - move from pending to used
        duration_days = leave_request.get_duration_days()
        leave_year = leave_request.start_date.year
        update_leave_balance_on_approval(session, leave_request.user_id, leave_request.leave_type, duration_days, leave_year)
        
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
        
        # Create web notification for leave approval
        try:
            notify_leave_status(session, leave_request.user_id, 'approved', leave_request.id)
        except Exception as e:
            logger.warning(f"Failed to create web notification for leave approval: {e}")
        
        return jsonify({'success': True, 'message': 'Leave request approved successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error approving leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to approve leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/reject', methods=['POST'])
@login_required
@require_permission('leaves.reject')
def reject_leave(leave_id):
    logger.info(f"Reject leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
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
        
        # Update leave balance - remove from pending
        duration_days = leave_request.get_duration_days()
        leave_year = leave_request.start_date.year
        balance = session.query(UserLeaveBalance).filter_by(user_id=leave_request.user_id, year=leave_year).first()
        print("Before rejection: pending =", balance.leaves_pending if balance else "No balance row")

        update_leave_balance_on_rejection(session, leave_request.user_id, leave_request.leave_type, duration_days, leave_year)

        balance = session.query(UserLeaveBalance).filter_by(user_id=leave_request.user_id, year=leave_year).first()
        print("After rejection: pending =", balance.leaves_pending if balance else "No balance row")
        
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
        
        # Create web notification for leave rejection
        try:
            notify_leave_status(session, leave_request.user_id, 'rejected', leave_request.id)
        except Exception as e:
            logger.warning(f"Failed to create web notification for leave rejection: {e}")
        
        return jsonify({'success': True, 'message': 'Leave request rejected successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error rejecting leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to reject leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/delete', methods=['DELETE'])
@login_required
@require_permission('leaves.delete')
def delete_leave(leave_id):
    logger.info(f"Delete leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
    session = get_db_session()
    try:
        leave_request = session.query(LeaveRequest).filter_by(id=leave_id).first()
        if not leave_request:
            logger.warning(f"Leave request {leave_id} not found")
            return jsonify({'success': False, 'error': 'Leave request not found'}), 404
        
        # Check if user can delete this leave request
        if current_user.role not in ['admin', 'hr'] and leave_request.user_id != current_user.discord_id:
            logger.warning(f"User {current_user.id} not authorized to delete leave {leave_id}")
            return jsonify({'success': False, 'error': 'Not authorized to delete this leave request'}), 403
        
        # Only allow deletion of pending requests
        if leave_request.status != 'pending':
            logger.warning(f"Cannot delete leave {leave_id} with status {leave_request.status}")
            return jsonify({'success': False, 'error': 'Only pending leave requests can be deleted'}), 400
        
        # Update leave balance - remove from pending
        duration_days = leave_request.get_duration_days()
        leave_year = leave_request.start_date.year
        
        update_leave_balance_on_rejection(session, leave_request.user_id, leave_request.leave_type, duration_days, leave_year)
        
        session.delete(leave_request)
        session.commit()
        logger.info(f"Leave request {leave_id} deleted successfully")
        
        return jsonify({'success': True, 'message': 'Leave request deleted successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error deleting leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to delete leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/view', methods=['GET'])
@login_required
@require_permission('leaves.view')
def view_leave_details(leave_id):
    logger.info(f"View leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
    session = get_db_session()
    try:
        leave_request = session.query(LeaveRequest).filter_by(id=leave_id).first()
        if not leave_request:
            logger.warning(f"Leave request {leave_id} not found")
            return jsonify({'success': False, 'error': 'Leave request not found'}), 404
        
        # Check if user can view this leave request
        if current_user.role not in ['admin', 'hr'] and leave_request.user_id != current_user.discord_id:
            logger.warning(f"User {current_user.id} not authorized to view leave {leave_id}")
            return jsonify({'success': False, 'error': 'Not authorized to view this leave request'}), 403
        
        # Get user details
        user = session.query(User).filter_by(discord_id=leave_request.user_id).first()
        user_name = user.name if user else 'Unknown User'
        
        # Get approver details
        approver_name = None
        if leave_request.approved_by:
            approver = session.query(User).filter_by(discord_id=leave_request.approved_by).first()
            approver_name = approver.name if approver else 'Unknown'
        
        leave_data = {
            'id': leave_request.id,
            'user_id': leave_request.user_id,
            'user_name': user_name,
            'start_date': leave_request.start_date.strftime('%Y-%m-%d') if leave_request.start_date else None,
            'end_date': leave_request.end_date.strftime('%Y-%m-%d') if leave_request.end_date else None,
            'duration_days': leave_request.get_duration_days(),
            'leave_type': leave_request.leave_type,
            'reason': leave_request.reason,
            'status': leave_request.status,
            'approved_by': leave_request.approved_by,
            'approved_by_name': approver_name,
            'rejection_reason': leave_request.rejection_reason,
            'created_at': leave_request.created_at.strftime('%Y-%m-%d %H:%M:%S') if leave_request.created_at else None,
            'updated_at': leave_request.updated_at.strftime('%Y-%m-%d %H:%M:%S') if leave_request.updated_at else None,
        }
        
        return jsonify({'success': True, 'leave': leave_data})
    except Exception as e:
        logger.error(f"Error viewing leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to view leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/api/leaves/<int:leave_id>/cancel', methods=['POST'])
@login_required
@require_permission('leaves.cancel')
def cancel_leave(leave_id):
    logger.info(f"Cancel leave request {leave_id} by user {current_user.id} ({current_user.role})")
    
    session = get_db_session()
    try:
        leave_request = session.query(LeaveRequest).filter_by(id=leave_id).first()
        if not leave_request:
            logger.warning(f"Leave request {leave_id} not found")
            return jsonify({'success': False, 'error': 'Leave request not found'}), 404
        
        # Only allow users to cancel their own requests
        if leave_request.user_id != current_user.discord_id:
            logger.warning(f"User {current_user.id} not authorized to cancel leave {leave_id}")
            return jsonify({'success': False, 'error': 'Not authorized to cancel this leave request'}), 403
        
        # Only allow cancellation of pending requests
        if leave_request.status != 'pending':
            logger.warning(f"Cannot cancel leave {leave_id} with status {leave_request.status}")
            return jsonify({'success': False, 'error': 'Only pending leave requests can be cancelled'}), 400
        
        leave_request.status = 'cancelled'
        leave_request.updated_at = get_ist_now()
        
        # Update leave balance - remove from pending
        duration_days = leave_request.get_duration_days()
        leave_year = leave_request.start_date.year
        update_leave_balance_on_rejection(session, leave_request.user_id, leave_request.leave_type, duration_days, leave_year)
        
        session.commit()
        logger.info(f"Leave request {leave_id} cancelled successfully")
        
        return jsonify({'success': True, 'message': 'Leave request cancelled successfully'})
    except Exception as e:
        session.rollback()
        logger.error(f"Error cancelling leave {leave_id}: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': f'Failed to cancel leave: {str(e)}'}), 500
    finally:
        session.close()

@app.route('/leave-balances', methods=['GET'])
@login_required
@require_permission('leaves.balance_update')
def leave_balances():
    """HR page to update employee leave balances"""
    session = get_db_session()
    try:
        # Get all employees for selection
        employees = session.query(User).filter_by(is_active=True).order_by(User.name).all()
        current_year = date.today().year
        
        # Get selected employee and year from query params
        selected_user_id = request.args.get('user_id', '')
        selected_year = request.args.get('year', current_year, type=int)
        
        balance_data = None
        selected_user = None
        
        carry_forward_suggestion = None
        if selected_user_id:
            selected_user = session.query(User).filter_by(discord_id=selected_user_id).first()
            if selected_user:
                balance = get_or_create_user_leave_balance(session, selected_user_id, selected_year)
                balance_data = {
                    'earned_leaves_allocated': balance.earned_leaves_allocated,
                    'earned_leaves_used': balance.earned_leaves_used,
                    'earned_leaves_pending': balance.earned_leaves_pending,
                    'earned_leaves_carried_forward': balance.earned_leaves_carried_forward,
                    'casual_leaves_allocated': balance.casual_leaves_allocated,
                    'casual_leaves_used': balance.casual_leaves_used,
                    'casual_leaves_pending': balance.casual_leaves_pending,
                    'sick_leaves_allocated': balance.sick_leaves_allocated,
                    'sick_leaves_used': balance.sick_leaves_used,
                    'sick_leaves_pending': balance.sick_leaves_pending,
                    'comp_off_available': balance.comp_off_available,
                    'comp_off_used': balance.comp_off_used,
                    'lwp_days_used': balance.lwp_days_used
                }
                
                # Calculate suggested carry-forward from previous year
                carry_forward_suggestion = get_suggested_carry_forward(session, selected_user_id, selected_year)
        
        # Generate year options (current year and previous 2 years, next year)
        years = list(range(current_year - 2, current_year + 2))
        
        return render_template('leave_balances.html',
                             employees=employees,
                             selected_user=selected_user,
                             selected_year=selected_year,
                             years=years,
                             balance_data=balance_data,
                             carry_forward_suggestion=carry_forward_suggestion,
                             current_year=current_year)
    except Exception as e:
        logger.error(f"Error in leave_balances: {str(e)}", exc_info=True)
        flash(f'Error loading leave balances: {str(e)}', 'error')
        return render_template('leave_balances.html', employees=[], years=[current_year])
    finally:
        session.close()

@app.route('/api/leave-balances/update', methods=['POST'])
@login_required
@require_permission('leaves.balance_update')
def update_leave_balance():
    """API endpoint to update employee leave balance"""
    session = get_db_session()
    try:
        data = request.get_json()
        user_id = data.get('user_id')
        year = data.get('year', date.today().year)
        
        if not user_id:
            return jsonify({'success': False, 'error': 'User ID is required'}), 400
        
        # Get or create balance
        balance = get_or_create_user_leave_balance(session, user_id, year)
        
        # Update earned leave fields
        if 'earned_leaves_allocated' in data:
            balance.earned_leaves_allocated = float(data['earned_leaves_allocated'])
        if 'earned_leaves_used' in data:
            balance.earned_leaves_used = float(data['earned_leaves_used'])
        if 'earned_leaves_pending' in data:
            balance.earned_leaves_pending = float(data['earned_leaves_pending'])
        if 'earned_leaves_carried_forward' in data:
            balance.earned_leaves_carried_forward = float(data['earned_leaves_carried_forward'])
        
        # Update casual leave fields
        if 'casual_leaves_allocated' in data:
            balance.casual_leaves_allocated = float(data['casual_leaves_allocated'])
        if 'casual_leaves_used' in data:
            balance.casual_leaves_used = float(data['casual_leaves_used'])
        if 'casual_leaves_pending' in data:
            balance.casual_leaves_pending = float(data['casual_leaves_pending'])
        
        # Update sick leave fields
        if 'sick_leaves_allocated' in data:
            balance.sick_leaves_allocated = float(data['sick_leaves_allocated'])
        if 'sick_leaves_used' in data:
            balance.sick_leaves_used = float(data['sick_leaves_used'])
        if 'sick_leaves_pending' in data:
            balance.sick_leaves_pending = float(data['sick_leaves_pending'])
        
        # Update comp off
        if 'comp_off_available' in data:
            balance.comp_off_available = float(data['comp_off_available'])
        if 'comp_off_used' in data:
            balance.comp_off_used = float(data['comp_off_used'])
        
        # Update LWP
        if 'lwp_days_used' in data:
            balance.lwp_days_used = int(data['lwp_days_used'])
        
        balance.updated_at = get_ist_now()
        session.commit()
        
        logger.info(f"Leave balance updated for user {user_id}, year {year} by {current_user.id}")
        
        return jsonify({
            'success': True,
            'message': 'Leave balance updated successfully'
        })
    except Exception as e:
        session.rollback()
        logger.error(f"Error updating leave balance: {str(e)}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/members', methods=['GET'])
@login_required
@require_permission('projects.members.view')
def get_project_members(project_id):
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        members = session.query(ProjectMember).filter_by(project_id=project_id).all()
        member_list = []
        for member in members:
            user = session.query(User).filter_by(discord_id=member.user_id).first()
            member_list.append({
                'id': member.id,
                'user_id': member.user_id,
                'user_name': user.name if user else 'Unknown User',
                'role': member.role,
                'joined_at': member.joined_at.isoformat() if member.joined_at else None
            })
        
        return jsonify({'success': True, 'members': member_list})
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/members', methods=['POST'])
@login_required
@require_permission('projects.add_member')
def add_project_member(project_id):
    
    data = request.get_json()
    user_id = data.get('user_id')
    role = data.get('role', 'member')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID required'}), 400
    
    if role not in ['member', 'lead', 'manager']:
        return jsonify({'success': False, 'error': 'Invalid role'}), 400
    
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        # Check if user exists
        user = session.query(User).filter_by(discord_id=user_id).first()
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # Check if user is already a member
        existing_member = session.query(ProjectMember).filter_by(
            project_id=project_id, user_id=user_id
        ).first()
        if existing_member:
            return jsonify({'success': False, 'error': 'User is already a project member'}), 400
        
        # Add new member
        member = ProjectMember(
            project_id=project_id,
            user_id=user_id,
            role=role
        )
        session.add(member)
        session.commit()
        
        return jsonify({'success': True, 'message': f'User added to project as {role}'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/members/<int:member_id>', methods=['DELETE'])
@login_required
@require_permission('projects.remove_member')
def remove_project_member(project_id, member_id):
    
    session = get_db_session()
    try:
        member = session.query(ProjectMember).filter_by(
            id=member_id, project_id=project_id
        ).first()
        
        if not member:
            return jsonify({'success': False, 'error': 'Project member not found'}), 404
        
        # Don't allow removing the project manager
        project = session.query(Project).filter_by(id=project_id).first()
        if member.user_id == project.project_manager:
            return jsonify({'success': False, 'error': 'Cannot remove project manager'}), 400
        
        session.delete(member)
        session.commit()
        
        return jsonify({'success': True, 'message': 'Member removed from project'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/progress', methods=['POST'])
@login_required
@require_permission('projects.update_progress')
def update_project_progress(project_id):
    
    data = request.get_json()
    progress = data.get('progress')
    
    if progress is None or not (0 <= progress <= 100):
        return jsonify({'success': False, 'error': 'Progress must be between 0 and 100'}), 400
    
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        project.progress_percentage = progress
        project.updated_at = get_ist_now()
        session.commit()
        
        return jsonify({'success': True, 'message': 'Project progress updated'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/projects/<int:project_id>/available-users', methods=['GET'])
@login_required
@require_permission('projects.manage_members')
def get_available_users_for_project(project_id):
    """Get users that can be added to the project (not already members)"""
    
    session = get_db_session()
    try:
        project = session.query(Project).filter_by(id=project_id).first()
        if not project:
            return jsonify({'success': False, 'error': 'Project not found'}), 404
        
        # Get all active users
        all_users = session.query(User).filter_by(is_active=True).all()
        
        # Get existing project members
        existing_members = session.query(ProjectMember.user_id).filter_by(project_id=project_id).all()
        existing_member_ids = [member[0] for member in existing_members]
        
        # Filter out existing members
        available_users = []
        for user in all_users:
            if user.discord_id not in existing_member_ids:
                available_users.append({
                    'id': user.id,
                    'discord_id': user.discord_id,
                    'name': user.name,
                    'real_name': user.real_name,
                    'role': user.role,
                    'department': user.department,
                    'display_name': user.web_display_name
                })
        
        return jsonify({'success': True, 'users': available_users})
    finally:
        session.close()

# Rewards Management
@app.route('/rewards')
@login_required
@require_permission('rewards')
def rewards():
    """Rewards page - different views for admins vs normal users"""
    session = get_db_session()
    try:
        if current_user.role in ['admin', 'hr']:
            # Admin/HR view - show all rewards and management options
            rewards = session.query(Reward).order_by(Reward.points_required).all()
            
            # Get some statistics
            total_rewards = len(rewards)
            active_rewards = len([r for r in rewards if r.is_active])
            
            # Get top users by points for context
            top_users = session.query(UserPoints).order_by(UserPoints.points.desc()).limit(5).all()
            top_users_data = []
            for user_points in top_users:
                user = session.query(User).filter_by(discord_id=user_points.user_id).first()
                if user:
                    # Load settings for consistent level calculation
                    from utils.timezone import calculate_user_level
                    
                    top_users_data.append({
                        'name': user.name,
                        'points': user_points.points,
                        'level': calculate_user_level(user_points.points)
                    })
            
            return render_template('rewards.html', 
                                 rewards=rewards,
                                 total_rewards=total_rewards,
                                 active_rewards=active_rewards,
                                 top_users=top_users_data,
                                 is_admin=True)
        else:
            # Normal user view - show available rewards for redemption
            rewards = session.query(Reward).filter_by(is_active=True).order_by(Reward.points_required).all()
            
            # Get user's current points
            user_points_record = session.query(UserPoints).filter_by(user_id=current_user.discord_id).first()
            user_points = user_points_record.points if user_points_record else 0
            
            # Load settings for consistent calculations
            from utils.timezone import load_rewards_settings, calculate_user_level
            settings = load_rewards_settings()
            points_per_level = settings.get('points_per_level', 100)
            
            # Calculate user level and progress using settings
            user_level = calculate_user_level(user_points)
            points_in_level = user_points % points_per_level
            points_to_next = points_per_level - points_in_level
            level_progress = (points_in_level / points_per_level) * 100
            
            # Get user rank
            rank = session.query(UserPoints).filter(
                UserPoints.points > user_points
            ).count() + 1
            
            # Get total users for rank display
            total_users = session.query(UserPoints).count()
            
            # Get leaderboard (top 10 users for normal users)
            top_user_points = session.query(UserPoints).order_by(UserPoints.points.desc()).limit(10).all()
            leaderboard = []
            for user_points_data in top_user_points:
                user = session.query(User).filter_by(discord_id=user_points_data.user_id).first()
                if user:
                    leaderboard.append({
                        'discord_id': user.discord_id,
                        'name': user.name,
                        'points': user_points_data.points,
                        'level': calculate_user_level(user_points_data.points)
                    })
            
            # Create level badge
            if user_level >= 20:
                level_badge = "👑 Legendary"
                level_color = "purple"
            elif user_level >= 15:
                level_badge = "💎 Diamond"
                level_color = "blue"
            elif user_level >= 10:
                level_badge = "🔥 Master"
                level_color = "red"
            elif user_level >= 7:
                level_badge = "⭐ Expert"
                level_color = "yellow"
            elif user_level >= 5:
                level_badge = "🚀 Advanced"
                level_color = "green"
            elif user_level >= 3:
                level_badge = "🌟 Intermediate"
                level_color = "indigo"
            else:
                level_badge = "🌱 Beginner"
                level_color = "gray"
            
            # Get user's redemption history
            from models.database import RewardRedemption
            redemption_history = session.query(RewardRedemption).filter_by(
                user_id=current_user.discord_id
            ).order_by(RewardRedemption.redeemed_at.desc()).limit(10).all()
            
            # Calculate redemption statistics
            total_redemptions = session.query(RewardRedemption).filter_by(
                user_id=current_user.discord_id
            ).count()
            
            total_points_spent = session.query(RewardRedemption).filter_by(
                user_id=current_user.discord_id
            ).with_entities(RewardRedemption.points_spent).all()
            total_points_spent = sum(redemption.points_spent for redemption in total_points_spent)

            user_data = {
                'points': user_points,
                'level': user_level,
                'level_badge': level_badge,
                'level_color': level_color,
                'points_to_next': points_to_next,
                'level_progress': level_progress,
                'rank': rank,
                'total_users': total_users,
                'leaderboard': leaderboard,
                'total_redemptions': total_redemptions,
                'total_points_spent': total_points_spent
            }
            
            return render_template('rewards.html', 
                                 rewards=rewards,
                                 user_data=user_data,
                                 redemption_history=redemption_history,
                                 is_admin=False)
    finally:
        session.close()

@app.route('/rewards/add', methods=['GET', 'POST'])
@login_required
@require_permission('rewards.add')
def add_reward():
    """Add new reward"""
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            reward = Reward(
                name=request.form['name'],
                description=request.form['description'],
                points_required=int(request.form['points_required']),
                is_active=request.form.get('is_active') == 'on'
            )
            session.add(reward)
            session.commit()
            flash('Reward created successfully!', 'success')
            return redirect(url_for('rewards'))
        except Exception as e:
            session.rollback()
            flash(f'Error creating reward: {str(e)}', 'error')
        finally:
            session.close()
    
    return render_template('add_reward.html')

@app.route('/rewards/<int:reward_id>/edit', methods=['GET', 'POST'])
@login_required
@require_permission('rewards.edit')
def edit_reward(reward_id):
    """Edit existing reward"""
    
    session = get_db_session()
    try:
        reward = session.query(Reward).filter_by(id=reward_id).first()
        if not reward:
            flash('Reward not found.', 'error')
            return redirect(url_for('rewards'))
        
        if request.method == 'POST':
            try:
                reward.name = request.form['name']
                reward.description = request.form['description']
                reward.points_required = int(request.form['points_required'])
                reward.is_active = request.form.get('is_active') == 'on'
                reward.updated_at = get_ist_now()
                session.commit()
                flash('Reward updated successfully!', 'success')
                return redirect(url_for('rewards'))
            except Exception as e:
                session.rollback()
                flash(f'Error updating reward: {str(e)}', 'error')
        
        return render_template('edit_reward.html', reward=reward)
    finally:
        session.close()

@app.route('/rewards/analytics')
@login_required
@require_permission('rewards.analytics')
def rewards_analytics():
    """Rewards analytics page"""
    
    session = get_db_session()
    try:
        # Get analytics data
        total_rewards = session.query(Reward).count()
        active_rewards = session.query(Reward).filter_by(is_active=True).count()
        
        # Get user points statistics
        user_points = session.query(UserPoints).all()
        total_points_distributed = sum(up.points for up in user_points)
        active_users = len(user_points)
        
        analytics_data = {
            'total_rewards': total_rewards,
            'active_rewards': active_rewards,
            'total_points_distributed': total_points_distributed,
            'active_users': active_users
        }
        
        return render_template('rewards_analytics.html', analytics=analytics_data)
    finally:
        session.close()

@app.route('/rewards/settings', methods=['GET', 'POST'])
@login_required
@require_permission('rewards.settings')
def rewards_settings():
    """Rewards system settings"""
    
    if request.method == 'POST':
        try:
            # Get form data
            settings_data = {
                'task_completion_points': int(request.form.get('task_completion_points', 10)),
                'project_completion_bonus': int(request.form.get('project_completion_bonus', 50)),
                'high_priority_multiplier': float(request.form.get('high_priority_multiplier', 2.0)),
                'deadline_bonus': int(request.form.get('deadline_bonus', 5)),
                'min_points_required': int(request.form.get('min_points_required', 50)),
                'max_points_required': int(request.form.get('max_points_required', 2000)),
                'auto_approve_rewards': bool(request.form.get('auto_approve_rewards')),
                'allow_partial_redemption': bool(request.form.get('allow_partial_redemption')),
                'notify_points_earned': bool(request.form.get('notify_points_earned')),
                'notify_reward_redeemed': bool(request.form.get('notify_reward_redeemed')),
                'notify_new_rewards': bool(request.form.get('notify_new_rewards')),
                'weekly_points_summary': bool(request.form.get('weekly_points_summary')),
                'enable_levels': bool(request.form.get('enable_levels')),
                'points_per_level': int(request.form.get('points_per_level', 100)),
                'max_level': int(request.form.get('max_level', 20)),
                'updated_by': current_user.name,
                'updated_at': get_ist_now().isoformat()
            }
            
            # Save settings to a JSON file (simple approach)
            import os
            import json
            settings_file = 'rewards_settings.json'
            
            with open(settings_file, 'w') as f:
                json.dump(settings_data, f, indent=2)
            
            # Trigger Discord bot to reload settings (if it's running)
            try:
                from utils.discord_messaging import notify_settings_update
                notify_settings_update("Rewards settings updated from web interface")
            except Exception as bot_error:
                logger.warning(f"Could not notify Discord bot of settings update: {bot_error}")
            
            # Create audit log entry
            session = get_db_session()
            try:
                create_smart_audit_log(
                    session=session,
                    user_id=current_user.discord_id or str(current_user.id),
                    action_type='update',
                    resource_type='settings',
                    resource_id='rewards_settings',
                    changes_summary=f"Updated rewards system settings - Discord bot will be notified",
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent', 'Unknown')
                )
            finally:
                session.close()
            
            flash('Rewards settings updated successfully! Discord bot has been notified to reload settings.', 'success')
            return redirect(url_for('rewards_settings'))
            
        except Exception as e:
            flash(f'Error updating settings: {str(e)}', 'error')
            return redirect(url_for('rewards_settings'))
    
    # Load current settings
    settings = {
        'task_completion_points': 10,
        'project_completion_bonus': 50,
        'high_priority_multiplier': 2.0,
        'deadline_bonus': 5,
        'min_points_required': 50,
        'max_points_required': 2000,
        'auto_approve_rewards': True,
        'allow_partial_redemption': False,
        'notify_points_earned': True,
        'notify_reward_redeemed': True,
        'notify_new_rewards': True,
        'weekly_points_summary': False,
        'enable_levels': True,
        'points_per_level': 100,
        'max_level': 20
    }
    
    # Try to load from file
    try:
        import os
        import json
        settings_file = 'rewards_settings.json'
        if os.path.exists(settings_file):
            with open(settings_file, 'r') as f:
                saved_settings = json.load(f)
                settings.update(saved_settings)
    except Exception as e:
        logger.warning(f"Could not load rewards settings: {e}")
    
    return render_template('rewards_settings.html', settings=settings)

# API endpoints for reward management
@app.route('/api/rewards/<int:reward_id>/toggle', methods=['POST'])
@login_required
@require_permission('rewards.toggle')
def toggle_reward_status(reward_id):
    """Toggle reward active/inactive status"""
    
    session = get_db_session()
    try:
        reward = session.query(Reward).filter_by(id=reward_id).first()
        if not reward:
            return jsonify({'success': False, 'error': 'Reward not found'}), 404
        
        reward.is_active = not reward.is_active
        reward.updated_at = get_ist_now()
        session.commit()
        
        # Create audit log entry
        status_text = "activated" if reward.is_active else "deactivated"
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='update',
            resource_type='reward',
            resource_id=str(reward.id),
            changes_summary=f"Reward '{reward.name}' {status_text}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
        return jsonify({
            'success': True, 
            'message': f'Reward {status_text} successfully',
            'is_active': reward.is_active
        })
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/rewards/<int:reward_id>', methods=['DELETE'])
@login_required
@require_permission('rewards.delete')
def delete_reward(reward_id):
    """Delete a reward"""
    
    session = get_db_session()
    try:
        reward = session.query(Reward).filter_by(id=reward_id).first()
        if not reward:
            return jsonify({'success': False, 'error': 'Reward not found'}), 404
        
        reward_name = reward.name  # Store name before deletion
        session.delete(reward)
        session.commit()
        
        # Create audit log entry
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id or str(current_user.id),
            action_type='delete',
            resource_type='reward',
            resource_id=str(reward_id),
            changes_summary=f"Deleted reward '{reward_name}'",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent', 'Unknown')
        )
        
        return jsonify({'success': True, 'message': 'Reward deleted successfully'})
    except Exception as e:
        session.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/rewards/<int:reward_id>/redeem', methods=['POST'])
@login_required
@require_permission('rewards.redeem')
def redeem_reward(reward_id):
    """Redeem a reward with user points"""
    if not current_user.discord_id:
        return jsonify({'success': False, 'error': 'Discord account not connected'})
    
    session = get_db_session()
    try:
        # Get the reward
        reward = session.get(Reward, reward_id)
        if not reward or not reward.is_active:
            return jsonify({'success': False, 'error': 'Reward not found or inactive'})
        
        # Get user points
        user_points = session.query(UserPoints).filter_by(user_id=current_user.discord_id).first()
        if not user_points or user_points.points < reward.points_required:
            return jsonify({'success': False, 'error': 'Insufficient points'})
        
        # Deduct points
        user_points.points -= reward.points_required
        
        # Create redemption record for history tracking
        from models.database import RewardRedemption
        redemption = RewardRedemption(
            user_id=current_user.discord_id,
            reward_id=reward_id,
            points_spent=reward.points_required,
            redeemed_via='web'
        )
        session.add(redemption)
        session.commit()
        
        # Send Discord notification (queue for background processing)
        try:
            from utils.discord_messaging import send_discord_notification
            
            message_data = {
                'title': '🎁 Reward Redeemed!',
                'description': f'You have successfully redeemed: **{reward.name}**',
                'fields': [
                    {'name': 'Reward', 'value': reward.name, 'inline': True},
                    {'name': 'Points Used', 'value': str(reward.points_required), 'inline': True},
                    {'name': 'Remaining Points', 'value': str(user_points.points), 'inline': True}
                ],
                'color': 0x00FF00,
                'footer': 'Thank you for your hard work! 🌟'
            }
            
            send_discord_notification(
                current_user.discord_id,
                'reward_redemption',
                '🎁 Reward Redeemed!',
                f'You have successfully redeemed: {reward.name}',
                message_data,
                'high'
            )
        except Exception as e:
            logger.error(f"Error queuing Discord message: {e}")
        
        # Create web notification for reward redemption (user notification)
        try:
            create_web_notification(
                session=session,
                user_id=current_user.discord_id,
                title=f"Reward Redeemed: {reward.name}",
                message=f"You successfully redeemed '{reward.name}' for {reward.points_required} points. Remaining points: {user_points.points}",
                notification_type='reward',
                priority='normal',
                icon='🎁',
                color='green',
                action_url='/rewards',
                action_text='View Rewards'
            )
        except Exception as e:
            logger.warning(f"Failed to create user web notification for reward redemption: {e}")
        
        # Create admin notifications for reward redemption
        try:
            admin_users = session.query(User).filter(
                User.role.in_(['admin', 'hr']),
                User.is_active == True
            ).all()
            
            for admin_user in admin_users:
                create_web_notification(
                    session=session,
                    user_id=admin_user.discord_id,
                    title=f"Reward Redeemed: {current_user.name}",
                    message=f"{current_user.name} redeemed '{reward.name}' for {reward.points_required} points. Please provide the physical reward to the employee.",
                    notification_type='reward',
                    priority='high',
                    icon='🎁',
                    color='purple',
                    action_url='/rewards',
                    action_text='Manage Rewards',
                    related_id=str(reward_id)
                )
                
                # Send Discord notification to admin about reward redemption
                try:
                    message_data = {
                        'title': '🎁 Reward Redemption Alert',
                        'description': f'**{current_user.name}** has redeemed a reward that requires your attention.',
                        'fields': [
                            {'name': '👤 Employee', 'value': current_user.name, 'inline': True},
                            {'name': '🎁 Reward', 'value': reward.name, 'inline': True},
                            {'name': '💰 Points Used', 'value': str(reward.points_required), 'inline': True},
                            {'name': '📝 Action Required', 'value': 'Please provide the physical reward to the employee', 'inline': False}
                        ],
                        'color': 0x9B59B6,  # Purple
                        'footer': 'Admin Portal • Reward Management'
                    }
                    
                    send_discord_notification(
                        admin_user.discord_id,
                        'reward_redemption_admin',
                        '🎁 Reward Redemption Alert',
                        f'{current_user.name} redeemed {reward.name}',
                        message_data,
                        'high'
                    )
                except Exception as e:
                    logger.warning(f"Failed to send Discord notification to admin {admin_user.discord_id}: {e}")
                    
            logger.info(f"Created admin notifications for {len(admin_users)} admins about reward redemption")
        except Exception as e:
            logger.warning(f"Failed to create admin web notifications for reward redemption: {e}")
        
        return jsonify({
            'success': True, 
            'message': 'Reward redeemed successfully!',
            'remaining_points': user_points.points
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error redeeming reward {reward_id}: {e}")
        return jsonify({'success': False, 'error': str(e)})
    finally:
        session.close()

# Social Activities Management Routes
@app.route('/social-activities')
@login_required
@require_permission('social_activities')
def social_activities():
    """Social activities management page (admin only)"""
    
    session = get_db_session()
    try:
        # Get all social activities
        activities = session.query(SocialActivity).order_by(SocialActivity.category, SocialActivity.points_cost).all()
        
        # Get recent activity logs
        recent_logs = session.query(SocialActivityLog).order_by(SocialActivityLog.created_at.desc()).limit(20).all()
        
        # Add user names to logs
        for log in recent_logs:
            log.sender_name = log.get_sender_name(session)
            log.recipient_name = log.get_recipient_name(session)
        
        # Get statistics
        from sqlalchemy import func
        total_activities_sent = session.query(func.count(SocialActivityLog.id)).scalar() or 0
        total_points_spent = session.query(func.sum(SocialActivityLog.points_spent)).scalar() or 0
        
        # Most popular activity
        popular_activity = session.query(
            SocialActivity.display_name,
            func.count(SocialActivityLog.id).label('count')
        ).join(SocialActivityLog).group_by(SocialActivity.id).order_by(func.count(SocialActivityLog.id).desc()).first()
        
        stats = {
            'total_activities_sent': total_activities_sent,
            'total_points_spent': total_points_spent,
            'most_popular_activity': popular_activity.display_name if popular_activity else 'None',
            'popularity_count': popular_activity.count if popular_activity else 0
        }
        
        return render_template('social_activities.html', 
                             activities=activities,
                             recent_logs=recent_logs,
                             stats=stats)
    finally:
        session.close()

@app.route('/api/social-activities/<int:activity_id>/update', methods=['POST'])
@login_required
@require_permission('social_activities.update')
def update_social_activity(activity_id):
    """Update social activity settings"""
    
    data = request.get_json()
    
    session = get_db_session()
    try:
        activity = session.query(SocialActivity).filter_by(id=activity_id).first()
        if not activity:
            return jsonify({'success': False, 'error': 'Activity not found'}), 404
        
        # Update fields if provided
        if 'points_cost' in data:
            points_cost = int(data['points_cost'])
            if points_cost < 0 or points_cost > 100:
                return jsonify({'success': False, 'error': 'Points cost must be between 0 and 100'}), 400
            activity.points_cost = points_cost
        
        if 'is_active' in data:
            activity.is_active = bool(data['is_active'])
        
        if 'display_name' in data:
            activity.display_name = data['display_name'].strip()
        
        if 'description' in data:
            activity.description = data['description'].strip()
        
        activity.updated_at = get_ist_now()
        session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Activity "{activity.display_name}" updated successfully'
        })
        
    except ValueError:
        return jsonify({'success': False, 'error': 'Invalid points cost value'}), 400
    except Exception as e:
        session.rollback()
        logger.error(f"Error updating social activity {activity_id}: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/social-activities/<int:activity_id>/toggle', methods=['POST'])
@login_required
@require_permission('social_activities.toggle')
def toggle_social_activity(activity_id):
    """Toggle social activity active/inactive status"""
    
    session = get_db_session()
    try:
        activity = session.query(SocialActivity).filter_by(id=activity_id).first()
        if not activity:
            return jsonify({'success': False, 'error': 'Activity not found'}), 404
        
        activity.is_active = not activity.is_active
        activity.updated_at = get_ist_now()
        session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Activity "{activity.display_name}" {"activated" if activity.is_active else "deactivated"} successfully',
            'is_active': activity.is_active
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error toggling social activity {activity_id}: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/user/<user_id>/social-stats')
@login_required
@require_permission('social_activities.view_stats')
def get_user_social_stats_api(user_id):
    """Get social activity statistics for a specific user"""
    
    session = get_db_session()
    try:
        stats = get_user_social_stats(session, user_id)
        
        # Get user info
        user = session.query(User).filter_by(discord_id=user_id).first()
        user_name = user.name if user else 'Unknown User'
        
        return jsonify({
            'success': True,
            'user_name': user_name,
            'stats': stats
        })
        
    except Exception as e:
        logger.error(f"Error getting social stats for user {user_id}: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/social-activities/leaderboard')
@login_required
@require_permission('social_activities.leaderboard')
def social_activities_leaderboard():
    """Get social activities leaderboard"""
    session = get_db_session()
    try:
        from sqlalchemy import func
        
        # Top senders (most activities sent)
        top_senders = session.query(
            SocialActivityLog.sender_id,
            func.count(SocialActivityLog.id).label('activities_sent'),
            func.sum(SocialActivityLog.points_spent).label('points_spent')
        ).group_by(SocialActivityLog.sender_id).order_by(func.count(SocialActivityLog.id).desc()).limit(10).all()
        
        # Top receivers (most activities received)
        top_receivers = session.query(
            SocialActivityLog.recipient_id,
            func.count(SocialActivityLog.id).label('activities_received')
        ).group_by(SocialActivityLog.recipient_id).order_by(func.count(SocialActivityLog.id).desc()).limit(10).all()
        
        # Add user names
        senders_data = []
        for sender in top_senders:
            user = session.query(User).filter_by(discord_id=sender.sender_id).first()
            senders_data.append({
                'user_name': user.name if user else 'Unknown User',
                'activities_sent': sender.activities_sent,
                'points_spent': sender.points_spent or 0
            })
        
        receivers_data = []
        for receiver in top_receivers:
            user = session.query(User).filter_by(discord_id=receiver.recipient_id).first()
            receivers_data.append({
                'user_name': user.name if user else 'Unknown User',
                'activities_received': receiver.activities_received
            })
        
        return jsonify({
            'success': True,
            'top_senders': senders_data,
            'top_receivers': receivers_data
        })
        
    except Exception as e:
        logger.error(f"Error getting social activities leaderboard: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

# Notification Routes
@app.route('/notifications')
@login_required
@require_permission('notifications')
def notifications():
    """Display user notifications"""
    session = get_db_session()
    try:
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 15  # Show 15 notifications per page
        filter_type = request.args.get('filter', 'all', type=str)
        unread_only = request.args.get('unread_only', 'false', type=str).lower() == 'true'
        priority_filter = request.args.get('priority', 'all', type=str)
        
        # Build base query
        query = session.query(WebNotification).filter_by(user_id=current_user.discord_id, is_dismissed=False)
        
        # Apply filters
        if unread_only:
            query = query.filter_by(is_read=False)
        
        if filter_type != 'all':
            query = query.filter_by(notification_type=filter_type)

        # Priority filtering
        if priority_filter in ['priority', 'high_urgent']:
            query = query.filter(WebNotification.priority.in_(['high', 'urgent']))
        elif priority_filter in ['low', 'normal', 'high', 'urgent']:
            query = query.filter_by(priority=priority_filter)
        
        # Filter out expired notifications
        current_time = get_ist_now()
        query = query.filter(
            (WebNotification.expires_at.is_(None)) | 
            (WebNotification.expires_at > current_time)
        )
        
        # Order by creation date (most recent first)
        query = query.order_by(WebNotification.created_at.desc())
        
        # Calculate pagination
        total_notifications = query.count()
        total_pages = (total_notifications + per_page - 1) // per_page  # Ceiling division
        offset = (page - 1) * per_page
        
        # Get paginated notifications
        notifications = query.offset(offset).limit(per_page).all()
        
        # Get statistics for all notifications (not just current page)
        all_notifications_query = session.query(WebNotification).filter_by(user_id=current_user.discord_id, is_dismissed=False)
        all_notifications_query = all_notifications_query.filter(
            (WebNotification.expires_at.is_(None)) | 
            (WebNotification.expires_at > current_time)
        )
        all_notifications = all_notifications_query.all()
        
        # Calculate statistics
        unread_notifications = get_unread_notification_count(session, current_user.discord_id)
        high_priority_notifications = len([n for n in all_notifications if n.priority in ['high', 'urgent']])
        
        # Count notifications read today
        from datetime import date
        today = date.today()
        read_today_notifications = len([n for n in all_notifications if n.is_read and n.read_at and n.read_at.date() == today])
        
        # Create pagination info
        pagination = {
            'page': page,
            'per_page': per_page,
            'total': total_notifications,
            'total_pages': total_pages,
            'has_prev': page > 1,
            'has_next': page < total_pages,
            'prev_num': page - 1 if page > 1 else None,
            'next_num': page + 1 if page < total_pages else None
        }
        
        return render_template('notifications.html',
                             notifications=notifications,
                             total_notifications=total_notifications,
                             unread_notifications=unread_notifications,
                             high_priority_notifications=high_priority_notifications,
                             read_today_notifications=read_today_notifications,
                             pagination=pagination,
                             current_filter=filter_type,
                             current_unread_only=unread_only,
                             current_priority=priority_filter)
    finally:
        session.close()

@app.route('/api/notifications', methods=['GET'])
@login_required
@require_permission('notifications.api')
def api_notifications():
    """Get notifications via API"""
    session = get_db_session()
    try:
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 20))
        filter_type = request.args.get('filter', 'all')
        unread_only = request.args.get('unread_only', 'false').lower() == 'true'
        priority_filter = request.args.get('priority', 'all')
        
        # Calculate offset
        offset = (page - 1) * limit
        
        # Get notifications
        query = session.query(WebNotification).filter_by(user_id=current_user.discord_id, is_dismissed=False)
        
        if unread_only:
            query = query.filter_by(is_read=False)
        
        if filter_type != 'all':
            query = query.filter_by(notification_type=filter_type)

        # Priority filtering
        if priority_filter in ['priority', 'high_urgent']:
            query = query.filter(WebNotification.priority.in_(['high', 'urgent']))
        elif priority_filter in ['low', 'normal', 'high', 'urgent']:
            query = query.filter_by(priority=priority_filter)
        
        # Filter out expired notifications
        current_time = get_ist_now()
        query = query.filter(
            (WebNotification.expires_at.is_(None)) | 
            (WebNotification.expires_at > current_time)
        )
        
        notifications = query.order_by(WebNotification.created_at.desc()).offset(offset).limit(limit).all()
        
        # Convert to dict for JSON response
        notifications_data = []
        for notification in notifications:
            notifications_data.append({
                'id': notification.id,
                'title': notification.title,
                'message': notification.message,
                'notification_type': notification.notification_type,
                'priority': notification.priority,
                'icon': notification.icon,
                'color': notification.color,
                'action_url': notification.action_url,
                'action_text': notification.action_text,
                'is_read': notification.is_read,
                'created_at': notification.created_at.isoformat(),
                'read_at': notification.read_at.isoformat() if notification.read_at else None
            })
        
        return jsonify({
            'success': True,
            'notifications': notifications_data,
            'page': page,
            'limit': limit
        })
        
    except Exception as e:
        logger.error(f"Error getting notifications: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/notifications/<int:notification_id>/read', methods=['POST'])
@login_required
@require_permission('notifications.read')
def api_mark_notification_read(notification_id):
    """Mark a notification as read"""
    session = get_db_session()
    try:
        # Get the notification
        notification = session.query(WebNotification).filter_by(
            id=notification_id, 
            user_id=str(current_user.discord_id)
        ).first()
        
        if not notification:
            return jsonify({'success': False, 'error': 'Notification not found'}), 404
        
        # Mark as read
        notification.mark_as_read()
        session.commit()
        
        return jsonify({'success': True, 'message': 'Notification marked as read'})
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error marking notification as read: {e}")
        return jsonify({'success': False, 'error': 'Failed to mark notification as read'}), 500
    finally:
        session.close()

@app.route('/api/notifications/<int:notification_id>/dismiss', methods=['POST'])
@login_required
@require_permission('notifications.dismiss')
def api_dismiss_notification(notification_id):
    """Dismiss a notification"""
    session = get_db_session()
    try:
        # Get the notification
        notification = session.query(WebNotification).filter_by(
            id=notification_id, 
            user_id=str(current_user.discord_id)
        ).first()
        
        if not notification:
            return jsonify({'success': False, 'error': 'Notification not found'}), 404
        
        # Dismiss the notification
        notification.dismiss()
        session.commit()
        
        return jsonify({'success': True, 'message': 'Notification dismissed'})
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error dismissing notification: {e}")
        return jsonify({'success': False, 'error': 'Failed to dismiss notification'}), 500
    finally:
        session.close()

@app.route('/api/notifications/mark-all-read', methods=['POST'])
@login_required
@require_permission('notifications.mark_all_read')
def api_mark_all_notifications_read():
    """Mark all notifications as read for the current user"""
    session = get_db_session()
    try:
        # Get all unread notifications for the user
        unread_notifications = session.query(WebNotification).filter_by(
            user_id=str(current_user.discord_id),
            is_read=False,
            is_dismissed=False
        ).all()
        
        # Mark them all as read
        for notification in unread_notifications:
            notification.mark_as_read()
        
        session.commit()
        
        return jsonify({
            'success': True, 
            'message': f'Marked {len(unread_notifications)} notifications as read',
            'count': len(unread_notifications)
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error marking all notifications as read: {e}")
        return jsonify({'success': False, 'error': 'Failed to mark all notifications as read'}), 500
    finally:
        session.close()

@app.route('/api/notifications/unread-count', methods=['GET'])
@login_required
@require_permission('notifications.unread_count')
def api_unread_notification_count():
    """Get count of unread notifications"""
    session = get_db_session()
    try:
        count = get_unread_notification_count(session, current_user.discord_id)
        return jsonify({'success': True, 'count': count})
        
    except Exception as e:
        logger.error(f"Error getting unread notification count: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        session.close()



# Template helper for unread notification count
@app.template_global()
def get_unread_notification_count_template():
    """Template function to get unread notification count for current user"""
    if not current_user.is_authenticated:
        return 0
    
    session = get_db_session()
    try:
        return get_unread_notification_count(session, current_user.discord_id)
    except:
        return 0
    finally:
        session.close()

# Department Management Routes
@app.route('/departments')
@login_required
@require_permission('departments')
def departments():
    """Department management page"""
    session = get_db_session()
    try:
        from models.database import Department
        # Fetch all departments, not just active
        departments = session.query(Department).order_by(Department.name).all()
        
        # Get employee counts for each department
        for dept in departments:
            dept.employee_count = dept.get_employee_count(session)
        
        return render_template('departments.html', departments=departments)
    except Exception as e:
        flash(f'Error loading departments: {str(e)}', 'error')
        return redirect(url_for('dashboard'))
    finally:
        session.close()

@app.route('/api/departments', methods=['POST'])
@login_required
@require_permission('departments.add')
def add_department():
    """Add new department"""
    session = get_db_session()
    try:
        from models.database import Department
        
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        color = data.get('color', '#0066cc').strip()
        
        if not name:
            return jsonify({'error': 'Department name is required'}), 400
        
        # Check if department already exists
        existing = session.query(Department).filter_by(name=name).first()
        if existing:
            return jsonify({'error': 'Department name already exists'}), 400
        
        # Create new department
        department = Department(
            name=name,
            description=description,
            color=color,
            is_active=True
        )
        
        session.add(department)
        session.commit()
        
        return jsonify({
            'success': True,
            'department': {
                'id': department.id,
                'name': department.name,
                'description': department.description,
                'color': department.color,
                'employee_count': 0
            }
        })
        
    except Exception as e:
        session.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/departments/<int:dept_id>', methods=['PUT'])
@login_required
@require_permission('departments.edit')
def edit_department(dept_id):
    """Edit department details"""
    session = get_db_session()
    try:
        from models.database import Department
        
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        color = data.get('color', '#0066cc').strip()
        
        if not name:
            return jsonify({'error': 'Department name is required'}), 400
        
        department = session.query(Department).filter_by(id=dept_id).first()
        if not department:
            return jsonify({'error': 'Department not found'}), 404
        
        # Check if name already exists (excluding current department)
        existing = session.query(Department).filter(
            Department.name == name,
            Department.id != dept_id
        ).first()
        if existing:
            return jsonify({'error': 'Department name already exists'}), 400
        
        # Update department details
        department.name = name
        department.description = description
        department.color = color
        department.updated_at = get_ist_now()
        
        session.commit()
        
        return jsonify({
            'success': True,
            'department': {
                'id': department.id,
                'name': department.name,
                'description': department.description,
                'color': department.color,
                'employee_count': department.get_employee_count(session)
            },
            'message': 'Department updated successfully'
        })
        
    except Exception as e:
        session.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/departments/<int:dept_id>/toggle', methods=['POST'])
@login_required
@require_permission('departments.toggle')
def toggle_department_status(dept_id):
    """Toggle department active status"""
    session = get_db_session()
    try:
        from models.database import Department
        
        department = session.query(Department).filter_by(id=dept_id).first()
        if not department:
            return jsonify({'error': 'Department not found'}), 404
        
        department.is_active = not department.is_active
        session.commit()
        
        return jsonify({
            'success': True,
            'is_active': department.is_active,
            'message': f'Department {"activated" if department.is_active else "deactivated"} successfully'
        })
        
    except Exception as e:
        session.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        session.close()

@app.route('/api/departments/<int:dept_id>/employees', methods=['GET'])
@login_required
@require_permission('departments.view_employees')
def get_department_employees(dept_id):
    """Get employees in a specific department"""
    session = get_db_session()
    try:
        from models.database import Department, User
        
        # Get department
        department = session.query(Department).filter_by(id=dept_id).first()
        if not department:
            return jsonify({'error': 'Department not found'}), 404
        
        # Get employees in this department
        employees = session.query(User).filter_by(department=department.name, is_active=True).all()
        
        employee_list = []
        for emp in employees:
            employee_list.append({
                'id': emp.id,
                'employee_id': emp.employee_id,
                'name': emp.name,
                'email': emp.email,
                'designation': emp.designation,
                'join_date': emp.join_date.strftime('%Y-%m-%d') if emp.join_date else None,
                'role': emp.role
            })
        
        return jsonify({
            'success': True,
            'department': department.name,
            'employees': employee_list,
            'count': len(employee_list)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        session.close()

# NEW: Applicant Tracking System (ATS) Routes

@app.route('/recruitment')
@login_required
@require_permission('recruitment')
def recruitment():
    """ATS - Applicant Tracking System main page"""
    
    db_session = get_db_session()
    try:
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        search = request.args.get('search', '')
        status_filter = request.args.get('status', '')
        job_filter = request.args.get('job', '')
        
        # Get job openings
        job_openings = db_session.query(JobOpening).order_by(JobOpening.created_at.desc()).all()
        
        # Build applications query with filters
        applications_query = db_session.query(JobApplication).join(JobOpening)
        
        if search:
            from sqlalchemy import or_
            applications_query = applications_query.filter(
                or_(
                    JobApplication.applicant_name.ilike(f'%{search}%'),
                    JobApplication.applicant_email.ilike(f'%{search}%'),
                    JobOpening.title.ilike(f'%{search}%')
                )
            )
        
        if status_filter:
            applications_query = applications_query.filter(JobApplication.status == status_filter)
        
        if job_filter:
            applications_query = applications_query.filter(JobApplication.job_opening_id == int(job_filter))
        
        # Get applications with limit and offset for manual pagination
        applications_query = applications_query.order_by(JobApplication.applied_at.desc())
        total = applications_query.count()
        applications = applications_query.offset((page - 1) * per_page).limit(per_page).all()
        
        # Create pagination object manually
        class PaginationHelper:
            def __init__(self, page, per_page, total, items):
                self.page = page
                self.per_page = per_page
                self.total = total
                self.items = items
                self.pages = (total + per_page - 1) // per_page
                self.has_prev = page > 1
                self.has_next = page < self.pages
                self.prev_num = page - 1 if self.has_prev else None
                self.next_num = page + 1 if self.has_next else None
            
            def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
                last = self.pages
                for num in range(1, last + 1):
                    if num <= left_edge or \
                       (self.page - left_current - 1 < num < self.page + right_current) or \
                       num > last - right_edge:
                        yield num
        
        applications_pagination = PaginationHelper(page, per_page, total, applications)
        
        # Calculate stats
        active_openings_count = db_session.query(JobOpening).filter_by(status='active').count()
        total_applications_count = db_session.query(JobApplication).count()
        pending_applications_count = db_session.query(JobApplication).filter_by(status='applied').count()
        hired_this_month_count = db_session.query(JobApplication).filter(
            JobApplication.status == 'hired',
            JobApplication.updated_at >= datetime.now().replace(day=1)
        ).count()
        
        # Group applications by status for pipeline view
        pipeline = {}
        for status in ['applied', 'screening', 'interview_scheduled', 'interviewed', 'offered', 'hired', 'rejected']:
            pipeline[status] = db_session.query(JobApplication).filter_by(status=status).all()
        
        return render_template('recruitment.html', 
                             job_openings=job_openings,
                             applications=applications,
                             applications_pagination=applications_pagination,
                             active_openings_count=active_openings_count,
                             total_applications_count=total_applications_count,
                             pending_applications_count=pending_applications_count,
                             hired_this_month_count=hired_this_month_count,
                             pipeline=pipeline,
                             current_search=search,
                             current_status_filter=status_filter,
                             current_job_filter=job_filter)
    finally:
        db_session.close()

@app.route('/recruitment/opening/add', methods=['POST'])
@login_required
@require_permission('recruitment.opening.add')
def add_job_opening():
    """Add new job opening (external posting)"""
    
    db_session = get_db_session()
    try:
        opening = JobOpening(
            title=request.form['title'],
            department=request.form['department'],
            description=request.form.get('description'),
            requirements=request.form.get('requirements'),
            location=request.form.get('location'),
            employment_type=request.form.get('employment_type', 'full_time'),
            experience_level=request.form.get('experience_level'),
            external_platform=request.form.get('external_platform'),
            external_url=request.form.get('external_url'),
            status=request.form.get('status', 'active'),
            priority=request.form.get('priority', 'medium'),
            positions_available=int(request.form.get('positions_available', 1)),
            budget_min=float(request.form['budget_min']) if request.form.get('budget_min') else None,
            budget_max=float(request.form['budget_max']) if request.form.get('budget_max') else None,
            created_by=current_user.discord_id
        )
        
        # Set dates if provided
        if request.form.get('posted_date'):
            opening.posted_date = datetime.strptime(request.form['posted_date'], '%Y-%m-%d')
        if request.form.get('closing_date'):
            opening.closing_date = datetime.strptime(request.form['closing_date'], '%Y-%m-%d')
        
        db_session.add(opening)
        db_session.commit()
        
        # Create smart audit log
        create_smart_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='create',
            resource_type='job_opening',
            resource_id=opening.id,
            changes_summary=f"Created job opening: {opening.title}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        flash('Job opening created successfully!', 'success')
        return redirect(url_for('recruitment'))
    except Exception as e:
        db_session.rollback()
        flash(f'Error creating job opening: {str(e)}', 'error')
        return redirect(url_for('recruitment'))
    finally:
        db_session.close()

@app.route('/recruitment/application/add', methods=['POST'])
@login_required
@require_permission('recruitment.application.add')
def add_job_application():
    """Add new job application"""
    
    db_session = get_db_session()
    try:
        import json
        
        # Parse skills if provided
        skills_text = request.form.get('key_skills', '')
        skills_list = [skill.strip() for skill in skills_text.split(',') if skill.strip()] if skills_text else []
        
        # Parse tags if provided
        tags_text = request.form.get('tags', '')
        tags_list = [tag.strip() for tag in tags_text.split(',') if tag.strip()] if tags_text else []
        
        application = JobApplication(
            job_opening_id=int(request.form['job_opening_id']),
            # Personal Information
            applicant_name=request.form['applicant_name'],
            applicant_email=request.form['applicant_email'],
            applicant_phone=request.form.get('applicant_phone'),
            applicant_city=request.form.get('applicant_city'),
            applicant_state=request.form.get('applicant_state'),
            applicant_country=request.form.get('applicant_country'),
            # Professional Information
            current_company=request.form.get('current_company'),
            current_designation=request.form.get('current_designation'),
            total_experience_years=int(request.form['total_experience_years']) if request.form.get('total_experience_years') else None,
            current_salary=float(request.form['current_salary']) if request.form.get('current_salary') else None,
            expected_salary=float(request.form['expected_salary']) if request.form.get('expected_salary') else None,
            notice_period_days=int(request.form['notice_period_days']) if request.form.get('notice_period_days') else None,
            # Portfolio and Links
            portfolio_url=request.form.get('portfolio_url'),
            linkedin_url=request.form.get('linkedin_url'),
            github_url=request.form.get('github_url'),
            # Application Details
            source=request.form.get('source'),
            assigned_to=request.form.get('assigned_to') if request.form.get('assigned_to') else None,
            key_skills=json.dumps(skills_list) if skills_list else None,
            tags=json.dumps(tags_list) if tags_list else None,
            internal_notes=request.form.get('internal_notes'),
            cover_letter=request.form.get('cover_letter'),
            status=request.form.get('status', 'applied')
        )
        
        # Set availability date if provided
        if request.form.get('availability_date'):
            application.availability_date = datetime.strptime(request.form['availability_date'], '%Y-%m-%d').date()
        
        db_session.add(application)
        db_session.commit()
        
        # Create smart audit log
        create_smart_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='create',
            resource_type='job_application',
            resource_id=application.id,
            changes_summary=f"Added application for {application.applicant_name}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        flash('Application added successfully!', 'success')
        return redirect(url_for('recruitment'))
    except Exception as e:
        db_session.rollback()
        flash(f'Error adding application: {str(e)}', 'error')
        return redirect(url_for('recruitment'))
    finally:
        db_session.close()

@app.route('/recruitment/application/<int:app_id>/update', methods=['POST'])
@login_required
@require_permission('recruitment.application.update')
def update_application():
    """Update application status and details"""
    
    db_session = get_db_session()
    try:
        app_id = int(request.form['application_id'])
        application = db_session.get(JobApplication, app_id)
        
        if not application:
            return jsonify({'success': False, 'message': 'Application not found'}), 404
        
        old_status = application.status
        
        # Update fields
        if 'status' in request.form:
            application.status = request.form['status']
        if 'assigned_to' in request.form:
            application.assigned_to = request.form['assigned_to'] if request.form['assigned_to'] else None
        if 'internal_notes' in request.form:
            application.internal_notes = request.form['internal_notes']
        if 'rejection_reason' in request.form:
            application.rejection_reason = request.form['rejection_reason']
        
        # Handle tags
        if 'tags' in request.form:
            import json
            tags_text = request.form['tags']
            tags_list = [tag.strip() for tag in tags_text.split(',') if tag.strip()] if tags_text else []
            application.tags = json.dumps(tags_list) if tags_list else None
        
        db_session.commit()
        
        # Create audit log
        changes_summary = f"Updated application for {application.applicant_name}"
        if old_status != application.status:
            changes_summary += f" (status: {old_status} → {application.status})"
        
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='job_application',
            resource_id=application.id,
            changes_summary=changes_summary,
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({'success': True, 'message': 'Application updated successfully'})
    except Exception as e:
        db_session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        db_session.close()

@app.route('/recruitment/interview/schedule', methods=['POST'])
@login_required
@require_permission('recruitment.interview.schedule')
def schedule_interview():
    """Schedule an interview for an application"""
    
    db_session = get_db_session()
    try:
        import json
        
        interview = Interview(
            application_id=int(request.form['application_id']),
            round_number=int(request.form.get('round_number', 1)),
            interview_type=request.form['interview_type'],
            title=request.form.get('title'),
            duration_minutes=int(request.form.get('duration_minutes', 60)),
            location=request.form.get('location'),
            meeting_link=request.form.get('meeting_link'),
            conducted_by=current_user.discord_id,
            notes=request.form.get('notes')
        )
        
        # Set scheduled date if provided
        if request.form.get('scheduled_date') and request.form.get('scheduled_time'):
            date_str = f"{request.form['scheduled_date']} {request.form['scheduled_time']}"
            interview.scheduled_date = datetime.strptime(date_str, '%Y-%m-%d %H:%M')
        
        # Handle interviewer names
        if request.form.get('interviewer_names'):
            names = [name.strip() for name in request.form['interviewer_names'].split(',') if name.strip()]
            interview.interviewer_names = json.dumps(names)
        
        db_session.add(interview)
        
        # Update application status if needed
        application = db_session.get(JobApplication, interview.application_id)
        if application and application.status == 'applied':
            application.status = 'interview_scheduled'
            application.next_interview_scheduled = interview.scheduled_date
        
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='create',
            resource_type='interview',
            resource_id=interview.id,
            changes_summary=f"Scheduled {interview.interview_type} interview for {application.applicant_name}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({'success': True, 'message': 'Interview scheduled successfully'})
    except Exception as e:
        db_session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        db_session.close()

@app.route('/recruitment/application/<int:app_id>/view')
@login_required
@require_permission('recruitment.application.view')
def view_application(app_id):
    """View application details"""
    
    db_session = get_db_session()
    try:
        application = db_session.get(JobApplication, app_id)
        if not application:
            return jsonify({'success': False, 'message': 'Application not found'}), 404
        
        # Get interview feedback
        interviews = db_session.query(Interview).filter_by(application_id=app_id).order_by(Interview.scheduled_date.desc()).all()
        
        interview_data = []
        for interview in interviews:
            interview_data.append({
                'id': interview.id,
                'interview_type': interview.interview_type,
                'interview_date': interview.scheduled_date.strftime('%Y-%m-%d %H:%M:%S') if interview.scheduled_date else None,
                'interviewer_names': interview.interviewer_names,
                'score': interview.score,
                'feedback': interview.feedback,
                'recommendation': interview.recommendation,
                'notes': interview.notes,
                'created_at': interview.created_at.strftime('%Y-%m-%d %H:%M:%S')
            })
        
        return jsonify({
            'success': True,
            'application': {
                'id': application.id,
                'applicant_name': application.applicant_name,
                'applicant_email': application.applicant_email,
                'applicant_phone': application.applicant_phone,
                'current_company': application.current_company,
                'current_designation': application.current_designation,
                'total_experience_years': application.total_experience_years,
                'current_salary': application.current_salary,
                'expected_salary': application.expected_salary,
                'linkedin_url': application.linkedin_url,
                'portfolio_url': application.portfolio_url,
                'github_url': application.github_url,
                'status': application.status,
                'source': application.source,
                'tags': application.tags,
                'internal_notes': application.internal_notes,
                'applied_at': application.applied_at.strftime('%Y-%m-%d %H:%M:%S'),
                'job_opening': {
                    'title': application.job_opening.title,
                    'department': application.job_opening.department
                },
                'interviews': interview_data
            }
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500
    finally:
        db_session.close()

@app.route('/recruitment/application/<int:app_id>/delete', methods=['POST'])
@login_required
@require_permission('recruitment.application.delete')
def delete_application(app_id):
    """Delete application"""
    
    db_session = get_db_session()
    try:
        application = db_session.get(JobApplication, app_id)
        if not application:
            flash('Application not found', 'error')
            return redirect(url_for('recruitment'))
        
        applicant_name = application.applicant_name
        db_session.delete(application)
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='delete',
            resource_type='job_application',
            resource_id=app_id,
            changes_summary=f"Deleted application for {applicant_name}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        flash('Application deleted successfully!', 'success')
        return redirect(url_for('recruitment'))
    except Exception as e:
        db_session.rollback()
        flash(f'Error deleting application: {str(e)}', 'error')
        return redirect(url_for('recruitment'))
    finally:
        db_session.close()

@app.route('/recruitment/opening/<int:opening_id>/close', methods=['POST'])
@login_required
def close_job_opening(opening_id):
    """Close job opening"""
    if not can_access_hr_features(current_user.role):
        return jsonify({'success': False, 'message': 'Access denied'}), 403
    
    db_session = get_db_session()
    try:
        opening = db_session.get(JobOpening, opening_id)
        if not opening:
            flash('Job opening not found', 'error')
            return redirect(url_for('recruitment'))
        
        opening.status = 'closed'
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='job_opening',
            resource_id=opening_id,
            changes_summary=f"Closed job opening: {opening.title}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        flash('Job opening closed successfully!', 'success')
        return redirect(url_for('recruitment'))
    except Exception as e:
        db_session.rollback()
        flash(f'Error closing job opening: {str(e)}', 'error')
        return redirect(url_for('recruitment'))
    finally:
        db_session.close()

@app.route('/recruitment/opening/<int:opening_id>/delete', methods=['POST'])
@login_required
@require_permission('recruitment.opening.delete')
def delete_job_opening(opening_id):
    """Delete job opening"""
    
    db_session = get_db_session()
    try:
        opening = db_session.get(JobOpening, opening_id)
        if not opening:
            flash('Job opening not found', 'error')
            return redirect(url_for('recruitment'))
        
        # Check if there are applications for this opening
        app_count = db_session.query(JobApplication).filter_by(job_opening_id=opening_id).count()
        if app_count > 0:
            flash(f'Cannot delete job opening with {app_count} applications. Close it instead.', 'error')
            return redirect(url_for('recruitment'))
        
        title = opening.title
        db_session.delete(opening)
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='delete',
            resource_type='job_opening',
            resource_id=opening_id,
            changes_summary=f"Deleted job opening: {title}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        flash('Job opening deleted successfully!', 'success')
        return redirect(url_for('recruitment'))
    except Exception as e:
        db_session.rollback()
        flash(f'Error deleting job opening: {str(e)}', 'error')
        return redirect(url_for('recruitment'))
    finally:
        db_session.close()

# Status update and feedback routes
@app.route('/recruitment/application/<int:app_id>/update-status', methods=['POST'])
@login_required
@require_permission('recruitment.application.update_status')
def update_application_status(app_id):
    """Update application status"""
    
    db_session = get_db_session()
    try:
        application = db_session.get(JobApplication, app_id)
        if not application:
            return jsonify({'success': False, 'message': 'Application not found'}), 404
            
        data = request.get_json()
        old_status = application.status
        new_status = data.get('status')
        
        if not new_status:
            return jsonify({'success': False, 'message': 'Status is required'}), 400
        
        application.status = new_status
        application.updated_at = datetime.utcnow()
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='job_application_status',
            resource_id=app_id,
            changes_summary=f"Status changed from {old_status} to {new_status} for {application.applicant_name}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({'success': True})
        
    except Exception as e:
        db_session.rollback()
        print(f"Error updating application status: {str(e)}")
        return jsonify({'success': False, 'message': f'Database error: {str(e)}'}), 500
    finally:
        db_session.close()

@app.route('/recruitment/application/<int:app_id>/add-feedback', methods=['POST'])
@login_required
@require_permission('recruitment.application.add_feedback')
def add_interview_feedback(app_id):
    """Add interview feedback"""
    
    db_session = get_db_session()
    try:
        application = db_session.get(JobApplication, app_id)
        if not application:
            return jsonify({'success': False, 'message': 'Application not found'}), 404
            
        data = request.get_json()
        
        # Create interview feedback record
        feedback = Interview(
            application_id=app_id,
            round_number=1,  # You might want to calculate this based on existing interviews
            interview_type=data.get('interview_type'),
            interviewer_names=f'["{data.get("interviewer_name")}"]',  # JSON format
            scheduled_date=datetime.utcnow(),
            status='completed',
            feedback=data.get('feedback'),
            score=data.get('rating'),
            recommendation=data.get('recommendation'),
            conducted_by=current_user.discord_id
        )
        
        db_session.add(feedback)
        
        # Update application status if it's not already interviewed or beyond
        if application.status in ['applied', 'screening', 'interview_scheduled']:
            application.status = 'interviewed'
            application.updated_at = datetime.utcnow()
        
        db_session.commit()
        
        # Create audit log
        create_audit_log(
            session=db_session,
            user_id=current_user.discord_id,
            action_type='create',
            resource_type='interview_feedback',
            resource_id=feedback.id,
            changes_summary=f"Added {data.get('interview_type')} feedback for {application.applicant_name} by {data.get('interviewer_name')}",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({'success': True})
        
    except Exception as e:
        db_session.rollback()
        print(f"Error adding interview feedback: {str(e)}")
        return jsonify({'success': False, 'message': f'Database error: {str(e)}'}), 500
    finally:
        db_session.close()

# NEW: Audit Trail Management Routes

# NEW: Audit Logs Routes

@app.route('/audit-logs')
@login_required
@require_permission('audit_logs')
def audit_logs():
    """Audit logs page - Admin only"""
    
    db_session = get_db_session()
    try:
        # Get recent audit logs
        audit_logs = db_session.query(SystemAuditLog).order_by(SystemAuditLog.timestamp.desc()).limit(100).all()
        
        # Get recent login logs
        login_logs = db_session.query(LoginLog).order_by(LoginLog.login_time.desc()).limit(100).all()
        
        # Add user names to login logs
        for login in login_logs:
            login.user_display_name = login.get_user_display_name(db_session)
            login.location_display = login.get_location_string()
            login.device_display = login.get_device_string()
        
        # Calculate stats for template
        today = datetime.now().date()
        total_activities_count = db_session.query(SystemAuditLog).count()
        todays_logins_count = db_session.query(LoginLog).filter(
            LoginLog.login_time >= today,
            LoginLog.success == True
        ).count()
        failed_attempts_count = db_session.query(LoginLog).filter_by(success=False).count()
        security_alerts_count = db_session.query(LoginLog).filter_by(is_suspicious=True).count()
        
        # Note: We don't log viewing of audit logs to prevent infinite loop and database bloat
        
        return render_template('audit_logs.html',
                             audit_logs=audit_logs,
                             login_logs=login_logs,
                             total_activities_count=total_activities_count,
                             todays_logins_count=todays_logins_count,
                             failed_attempts_count=failed_attempts_count,
                             security_alerts_count=security_alerts_count)
    finally:
        db_session.close()

@app.route('/audit/log-details/<int:log_id>')
@login_required
@require_permission('audit_logs.details')
def get_log_details(log_id):
    """Get detailed information about a specific audit log"""
    
    db_session = get_db_session()
    try:
        log = db_session.get(SystemAuditLog, log_id)
        if not log:
            return jsonify({'success': False, 'error': 'Log not found'}), 404
        
        return jsonify({
            'success': True,
            'log': {
                'timestamp': log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                'user_name': log.user_name,
                'action': log.action_type,
                'resource_type': log.resource_type,
                'ip_address': log.ip_address,
                'platform': log.platform,
                'request_method': log.request_method,
                'request_url': log.request_url,
                'user_agent': log.user_agent,
                'session_id': log.session_id,
                'description': log.changes_summary,
                'error_message': log.error_message,
                'is_suspicious': getattr(log, 'is_suspicious', False),
                'request_data': getattr(log, 'request_data', None)
            }
        })
    finally:
        db_session.close()

@app.route('/audit/export')
@login_required
@require_permission('audit_logs.export')
def export_audit_logs():
    """Export audit logs to CSV"""
    
    db_session = get_db_session()
    try:
        import csv
        from io import StringIO
        from flask import Response
        
        # Get all audit logs
        logs = db_session.query(SystemAuditLog).order_by(SystemAuditLog.timestamp.desc()).all()
        
        # Create CSV content
        output = StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow([
            'Timestamp', 'User', 'Action', 'Resource Type', 'Resource ID',
            'IP Address', 'User Agent', 'Description', 'Request Method', 'Request URL'
        ])
        
        # Write data
        for log in logs:
            writer.writerow([
                log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                log.user_name or 'System',
                log.action_type,
                log.resource_type,
                log.resource_id,
                log.ip_address,
                log.user_agent,
                log.changes_summary,
                log.request_method,
                log.request_url
            ])
        
        # Create response
        output.seek(0)
        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename=audit_logs_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'}
        )
    finally:
        db_session.close()

@app.route('/audit/cleanup', methods=['POST'])
@login_required
@require_permission('audit_logs.cleanup')
def cleanup_audit_logs():
    """Clean up old audit logs to manage database size"""
    
    db_session = get_db_session()
    try:
        # Get current stats
        before_stats = get_audit_log_stats(db_session)
        
        # Run cleanup with configurable retention period
        days_to_keep = int(request.form.get('days_to_keep', 90))
        if days_to_keep < 30:  # Minimum 30 days for compliance
            days_to_keep = 30
            
        result = cleanup_old_audit_logs(db_session, days_to_keep)
        
        if result:
            # Get stats after cleanup
            after_stats = get_audit_log_stats(db_session)
            
            # Log the cleanup action
            create_smart_audit_log(
                session=db_session,
                user_id=current_user.discord_id,
                action_type='system_cleanup',
                resource_type='audit_logs',
                changes_summary=f"Cleaned up {result['total_deleted']} old audit log entries (retention: {days_to_keep} days)",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent'),
                request_method=request.method,
                request_url=request.url
            )
            
            return jsonify({
                'success': True,
                'message': f'Cleanup completed successfully',
                'details': {
                    'total_deleted': result['total_deleted'],
                    'routine_logs_deleted': result['routine_logs_deleted'],
                    'old_logs_deleted': result['old_logs_deleted'],
                    'old_logins_deleted': result['old_logins_deleted'],
                    'logs_before': before_stats['total_audit_logs'] if before_stats else 0,
                    'logs_after': after_stats['total_audit_logs'] if after_stats else 0,
                    'retention_days': days_to_keep
                }
            })
        else:
            return jsonify({'success': False, 'message': 'Cleanup failed'}), 500
            
    except Exception as e:
        db_session.rollback()
        return jsonify({'success': False, 'message': f'Error: {str(e)}'}), 500
    finally:
        db_session.close()

@app.route('/audit/stats')
@login_required
def audit_log_stats_api():
    """Get audit log statistics"""
    if not can_access_admin_panel(current_user.discord_id, current_user.email):
        return jsonify({'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        stats = get_audit_log_stats(session)
        return jsonify(stats)
    except Exception as e:
        logger.error(f"Error getting audit log stats: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

# NEW: Bug Reporting Routes

@app.route('/bugs')
@login_required
@require_permission('bugs')
def bugs():
    """Bug reporting dashboard - accessible to testers and developers"""
    session = get_db_session()
    try:
        # Check if user has access to bug reporting
        user_role = current_user.role
        can_report_bugs = user_role in ['tester', 'admin', 'hr', 'developer', 'designer', 'content_writer', 'management']
        can_manage_bugs = user_role in ['developer', 'admin', 'hr', 'management', 'tester']
        
        if not can_report_bugs:
            flash('You do not have permission to access bug reporting.', 'error')
            return redirect(url_for('dashboard'))
        
        # Get filter parameters
        status_filter = request.args.get('status', 'all')
        severity_filter = request.args.get('severity', 'all')
        category_filter = request.args.get('category', 'all')
        assigned_filter = request.args.get('assigned', 'all')
        page = int(request.args.get('page', 1))
        per_page = 20
        
        # Build query based on user role and filters
        query = session.query(BugReport)
        
        # Role-based filtering for proper synchronization
        if user_role in ['admin', 'hr', 'management']:
            # Admin, HR, and management can see all bugs
            pass  # No filtering needed
        elif user_role in ['developer']:
            # Developers can see:
            # 1. All bugs assigned to them personally
            # 2. All bugs assigned to "developer" role (for role-based assignment)
            # 3. All unassigned bugs they can work on
            # 4. All open bugs that need attention
            query = query.filter(or_(
                BugReport.assigned_to == current_user.discord_id,  # Assigned to me personally
                BugReport.assigned_to == 'developer',              # Assigned to developer role
                BugReport.assigned_to.is_(None),                   # Unassigned bugs
                BugReport.status.in_(['new', 'assigned', 'in_progress'])  # Open bugs
            ))
        elif user_role in ['designer', 'content_writer']:
            # Technical roles can see:
            # 1. Bugs assigned to them personally  
            # 2. Bugs assigned to their role
            # 3. Bugs they can help with (UI/UX related for designers, content for content writers)
            query = query.filter(or_(
                BugReport.assigned_to == current_user.discord_id,  # Assigned to me personally
                BugReport.assigned_to == user_role,                # Assigned to my role
                BugReport.bug_type.in_(['ui', 'ux', 'content']) if user_role in ['designer', 'content_writer'] else True
            ))
        elif user_role == 'tester':
            # Testers can see:
            # 1. Bugs they reported
            # 2. Bugs assigned to them personally
            # 3. Bugs assigned to "tester" role
            # 4. Bugs in testing status
            query = query.filter(or_(
                BugReport.reported_by == current_user.discord_id,  # Bugs I reported
                BugReport.assigned_to == current_user.discord_id,  # Assigned to me personally
                BugReport.assigned_to == 'tester',                 # Assigned to tester role
                BugReport.status == 'testing'                      # Bugs in testing
            ))
        else:
            # Employee role can only see bugs they reported
            query = query.filter(BugReport.reported_by == current_user.discord_id)
        
        # Apply filters
        if status_filter != 'all':
            query = query.filter(BugReport.status == status_filter)
        if severity_filter != 'all':
            query = query.filter(BugReport.severity == severity_filter)
        if category_filter != 'all':
            query = query.filter(BugReport.category == category_filter)
        if assigned_filter != 'all':
            if assigned_filter == 'unassigned':
                query = query.filter(BugReport.assigned_to.is_(None))
            elif assigned_filter == 'me':
                query = query.filter(BugReport.assigned_to == current_user.discord_id)
        
        # Order strictly by creation date (newest first)
        query = query.order_by(BugReport.created_at.desc())
        
        # Pagination
        total = query.count()
        bugs = query.offset((page - 1) * per_page).limit(per_page).all()
        
        # Get statistics scoped to visibility for the current user
        bug_stats = get_bug_statistics_for_user(session, current_user.discord_id, user_role)
        
        # Get dropdown options from visible subset
        visible_categories_query = session.query(BugReport.category).filter(BugReport.category.isnot(None))
        if user_role in ['admin', 'hr', 'management']:
            pass
        elif user_role in ['developer']:
            visible_categories_query = visible_categories_query.filter(or_(
                BugReport.assigned_to == current_user.discord_id,
                BugReport.assigned_to == 'developer',
                BugReport.assigned_to.is_(None),
                BugReport.status.in_(['new', 'assigned', 'in_progress'])
            ))
        elif user_role in ['designer', 'content_writer']:
            visible_categories_query = visible_categories_query.filter(or_(
                BugReport.assigned_to == current_user.discord_id,
                BugReport.assigned_to == user_role,
                BugReport.bug_type.in_(['ui', 'ux', 'content'])
            ))
        elif user_role == 'tester':
            visible_categories_query = visible_categories_query.filter(or_(
                BugReport.reported_by == current_user.discord_id,
                BugReport.assigned_to == current_user.discord_id,
                BugReport.assigned_to == 'tester',
                BugReport.status == 'testing'
            ))
        else:
            visible_categories_query = visible_categories_query.filter(BugReport.reported_by == current_user.discord_id)
        categories = [cat[0] for cat in visible_categories_query.distinct().all()]
        categories = [cat[0] for cat in categories]
        
        # Get users and roles for assignment dropdown
        developers = []
        if can_manage_bugs:
            # Get individual users who can work on bugs
            developers = session.query(User).filter(
                User.role.in_(['developer', 'designer', 'tester', 'content_writer', 'admin', 'hr', 'management']),
                User.is_active == True
            ).order_by(User.name.asc()).all()
            
            # Add role-based assignments as pseudo-users at the beginning
            role_assignments = [
                {'discord_id': 'developer', 'name': '🧑‍💻 Assign to All Developers', 'role': 'role'},
                {'discord_id': 'tester', 'name': '🧪 Assign to All Testers', 'role': 'role'},
                {'discord_id': 'designer', 'name': '🎨 Assign to All Designers', 'role': 'role'},
                {'discord_id': 'content_writer', 'name': '✍️ Assign to All Content Writers', 'role': 'role'}
            ]
            
            # Convert to a format that includes both role assignments and individual users
            assignment_options = role_assignments + [{'discord_id': dev.discord_id, 'name': dev.name, 'role': dev.role} for dev in developers]
        
        return render_template('bugs.html',
                               bugs=bugs,
                               bug_stats=bug_stats,
                               categories=categories,
                               developers=developers,
                               assignment_options=assignment_options if can_manage_bugs else [],
                               can_report_bugs=can_report_bugs,
                               can_manage_bugs=can_manage_bugs,
                               status_filter=status_filter,
                               severity_filter=severity_filter,
                               category_filter=category_filter,
                               assigned_filter=assigned_filter,
                               page=page,
                               total=total,
                               per_page=per_page,
                               has_prev=page > 1,
                               has_next=page * per_page < total,
                               prev_num=page - 1 if page > 1 else None,
                               next_num=page + 1 if page * per_page < total else None,
                               db_session=session)  # Pass session for template use
        
    except Exception as e:
        logger.error(f"Error loading bugs page: {str(e)}")
        flash('Error loading bugs. Please try again.', 'error')
        return redirect(url_for('dashboard'))
    finally:
        session.close()

@app.route('/bugs/report', methods=['GET', 'POST'])
@login_required
@require_permission('bugs.report')
def report_bug():
    """Report a new bug - accessible to testers"""
    user_role = current_user.role
    can_report_bugs = user_role in ['tester', 'admin', 'hr', 'developer', 'designer', 'content_writer', 'management']
    can_assign_bugs = user_role in ['tester', 'admin', 'hr', 'developer', 'management']
    
    if not can_report_bugs:
        flash('You do not have permission to report bugs.', 'error')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Get form data
            title = request.form.get('title', '').strip()
            description = request.form.get('description', '').strip()
            steps_to_reproduce = request.form.get('steps_to_reproduce', '').strip()
            expected_behavior = request.form.get('expected_behavior', '').strip()
            actual_behavior = request.form.get('actual_behavior', '').strip()
            severity = request.form.get('severity', 'medium')
            priority = request.form.get('priority', 'medium')
            bug_type = request.form.get('bug_type', 'functional')
            category = request.form.get('category', '').strip()
            browser = request.form.get('browser', '').strip()
            operating_system = request.form.get('operating_system', '').strip()
            device_type = request.form.get('device_type', '').strip()
            screen_resolution = request.form.get('screen_resolution', '').strip()
            assigned_to = request.form.get('assigned_to', '').strip() if can_assign_bugs else None
            
            # Validation
            if not title or not description:
                flash('Title and description are required.', 'error')
                return redirect(url_for('report_bug'))
            
            # Create bug report
            bug = create_bug_report(
                session=session,
                title=title,
                description=description,
                reported_by=current_user.discord_id,
                severity=severity,
                priority=priority,
                bug_type=bug_type,
                category=category if category else None,
                steps_to_reproduce=steps_to_reproduce if steps_to_reproduce else None,
                expected_behavior=expected_behavior if expected_behavior else None,
                actual_behavior=actual_behavior if actual_behavior else None,
                browser=browser if browser else None,
                operating_system=operating_system if operating_system else None,
                device_type=device_type if device_type else None,
                screen_resolution=screen_resolution if screen_resolution else None
            )
            
            if bug:
                # Handle assignment if provided
                if assigned_to:
                    assign_bug(session, bug.id, assigned_to, current_user.discord_id, f"Bug assigned during creation")
                
                # Create audit log
                create_smart_audit_log(
                    session=session,
                    user_id=current_user.discord_id,
                    action_type='create',
                    resource_type='bug',
                    resource_id=str(bug.id),
                    changes_summary=f"Bug reported: {title}" + (f" and assigned to {get_user_display_name(session, assigned_to)}" if assigned_to else ""),
                    ip_address=request.remote_addr,
                    user_agent=request.headers.get('User-Agent'),
                    request_method=request.method,
                    request_url=request.url
                )
                
                flash(f'Bug #{bug.id} reported successfully!' + (" and assigned." if assigned_to else ""), 'success')
                return redirect(url_for('view_bug', bug_id=bug.id))
            else:
                flash('Error creating bug report. Please try again.', 'error')
                
        except Exception as e:
            logger.error(f"Error creating bug report: {str(e)}")
            flash('Error creating bug report. Please try again.', 'error')
        finally:
            session.close()
    
    # For GET requests, prepare assignment options if user can assign
    assignment_options = []
    if can_assign_bugs:
        session = get_db_session()
        try:
            # Get individual users who can work on bugs
            developers = session.query(User).filter(
                User.role.in_(['developer', 'designer', 'tester', 'content_writer', 'admin', 'hr', 'management']),
                User.is_active == True
            ).order_by(User.name.asc()).all()
            
            # Add role-based assignments as pseudo-users at the beginning
            role_assignments = [
                {'discord_id': 'developer', 'name': '🧑‍💻 Assign to All Developers', 'role': 'role'},
                {'discord_id': 'tester', 'name': '🧪 Assign to All Testers', 'role': 'role'},
                {'discord_id': 'designer', 'name': '🎨 Assign to All Designers', 'role': 'role'},
                {'discord_id': 'content_writer', 'name': '✍️ Assign to All Content Writers', 'role': 'role'}
            ]
            
            # Convert to a format that includes both role assignments and individual users
            assignment_options = role_assignments + [{'discord_id': dev.discord_id, 'name': dev.name, 'role': dev.role} for dev in developers]
            
        finally:
            session.close()
    
    return render_template('report_bug.html', 
                         can_assign_bugs=can_assign_bugs,
                         assignment_options=assignment_options)

@app.route('/bugs/<int:bug_id>')
@login_required
@require_permission('bugs.view')
def view_bug(bug_id):
    """View bug details"""
    session = get_db_session()
    try:
        bug = session.get(BugReport, bug_id)
        if not bug:
            flash('Bug not found.', 'error')
            return redirect(url_for('bugs'))
        
        # Check access permissions - More permissive for admin/management
        user_role = current_user.role
        can_view = False
        
        if user_role in ['admin', 'hr', 'management']:
            # Admin, HR, and management can view all bugs
            can_view = True
        elif user_role in ['developer', 'designer', 'content_writer']:
            # Developers and technical roles can view all bugs to help with fixes
            can_view = True
        elif user_role == 'tester':
            # Testers can view bugs they reported OR any bug assigned to them
            can_view = (bug.reported_by == current_user.discord_id or 
                       bug.assigned_to == current_user.discord_id)
        else:
            # Employee role can view bugs they reported
            can_view = bug.reported_by == current_user.discord_id
        
        if not can_view:
            flash('You do not have permission to view this bug.', 'error')
            return redirect(url_for('bugs'))
        
        # Get comments
        comments = session.query(BugComment).filter_by(bug_report_id=bug_id).order_by(BugComment.created_at.asc()).all()
        
        # Get attachments
        attachments = session.query(BugAttachment).filter_by(bug_report_id=bug_id).order_by(BugAttachment.uploaded_at.desc()).all()
        
        # Permission checks - Admin can always manage bugs, testers can also assign and update status
        can_manage_bugs = user_role in ['admin', 'hr', 'management', 'developer', 'tester']
        can_comment = user_role in ['tester', 'developer', 'designer', 'content_writer', 'admin', 'hr', 'management']
        
        # Get users and roles for assignment dropdown  
        developers = []
        assignment_options = []
        if can_manage_bugs:
            # Get individual users who can work on bugs
            developers = session.query(User).filter(
                User.role.in_(['developer', 'designer', 'tester', 'content_writer', 'admin', 'hr', 'management']),
                User.is_active == True
            ).order_by(User.name.asc()).all()
            
            # Add role-based assignments as pseudo-users at the beginning
            role_assignments = [
                {'discord_id': 'developer', 'name': '🧑‍💻 Assign to All Developers', 'role': 'role'},
                {'discord_id': 'tester', 'name': '🧪 Assign to All Testers', 'role': 'role'},
                {'discord_id': 'designer', 'name': '🎨 Assign to All Designers', 'role': 'role'},
                {'discord_id': 'content_writer', 'name': '✍️ Assign to All Content Writers', 'role': 'role'}
            ]
            
            # Convert to a format that includes both role assignments and individual users
            assignment_options = role_assignments + [{'discord_id': dev.discord_id, 'name': dev.name, 'role': dev.role} for dev in developers]
        
        return render_template('view_bug.html',
                               bug=bug,
                               comments=comments,
                               attachments=attachments,
                               developers=developers,
                               assignment_options=assignment_options,
                               can_manage_bugs=can_manage_bugs,
                               can_comment=can_comment,
                               db_session=session)  # Pass session for template use
        
    except Exception as e:
        logger.error(f"Error viewing bug {bug_id}: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        flash('Error loading bug details. Please try again.', 'error')
        return redirect(url_for('bugs'))
    finally:
        session.close()

@app.route('/api/bugs/<int:bug_id>/status', methods=['POST'])
@login_required
@require_permission('bugs.status.update')
def update_bug_status_api(bug_id):
    """Update bug status"""
    user_role = current_user.role
    if user_role not in ['developer', 'admin', 'hr', 'management', 'tester']:
        return jsonify({'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        new_status = request.json.get('status')
        comment = request.json.get('comment', '')
        
        if not new_status:
            return jsonify({'error': 'Status is required'}), 400
        
        # Update status
        success = update_bug_status(session, bug_id, new_status, current_user.discord_id, comment)
        
        if success:
            # Create audit log
            create_smart_audit_log(
                session=session,
                user_id=current_user.discord_id,
                action_type='update',
                resource_type='bug',
                resource_id=str(bug_id),
                changes_summary=f"Bug status changed to {new_status}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent'),
                request_method=request.method,
                request_url=request.url
            )
            
            return jsonify({'success': True, 'message': 'Bug status updated successfully'})
        else:
            return jsonify({'error': 'Failed to update bug status'}), 500
            
    except Exception as e:
        logger.error(f"Error updating bug status: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

@app.route('/api/bugs/<int:bug_id>/assign', methods=['POST'])
@login_required
@require_permission('bugs.assign')
def assign_bug_api(bug_id):
    """Assign bug to developer"""
    user_role = current_user.role
    if user_role not in ['developer', 'admin', 'hr', 'management', 'tester']:
        return jsonify({'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        assigned_to = request.json.get('assigned_to')
        comment = request.json.get('comment', '')
        
        if not assigned_to:
            return jsonify({'error': 'Assignee is required'}), 400
        
        # Assign bug
        success = assign_bug(session, bug_id, assigned_to, current_user.discord_id, comment)
        
        if success:
            # Send notification
            notify_bug_assignment(session, bug_id, assigned_to)
            
            # Create audit log
            create_smart_audit_log(
                session=session,
                user_id=current_user.discord_id,
                action_type='update',
                resource_type='bug',
                resource_id=str(bug_id),
                changes_summary=f"Bug assigned to {get_user_display_name(session, assigned_to)}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent'),
                request_method=request.method,
                request_url=request.url
            )
            
            return jsonify({'success': True, 'message': 'Bug assigned successfully'})
        else:
            return jsonify({'error': 'Failed to assign bug'}), 500
            
    except Exception as e:
        logger.error(f"Error assigning bug: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

@app.route('/api/bugs/<int:bug_id>/comment', methods=['POST'])
@login_required
@require_permission('bugs.comment')
def add_bug_comment_api(bug_id):
    """Add comment to bug"""
    user_role = current_user.role
    if user_role not in ['tester', 'developer', 'admin', 'hr', 'management']:
        return jsonify({'error': 'Unauthorized'}), 403
    
    session = get_db_session()
    try:
        comment_text = request.json.get('comment', '').strip()
        
        if not comment_text:
            return jsonify({'error': 'Comment is required'}), 400
        
        # Check if user can comment on this bug
        bug = session.get(BugReport, bug_id)
        if not bug:
            return jsonify({'error': 'Bug not found'}), 404
        
        can_comment = False
        if user_role in ['admin', 'hr', 'management']:
            can_comment = True
        elif user_role == 'developer':
            can_comment = (bug.assigned_to == current_user.discord_id or 
                          bug.status in ['new', 'assigned', 'in_progress'])
        elif user_role == 'tester':
            can_comment = bug.reported_by == current_user.discord_id
        
        if not can_comment:
            return jsonify({'error': 'You cannot comment on this bug'}), 403
        
        # Create comment
        comment = create_bug_comment(session, bug_id, current_user.discord_id, comment_text)
        
        if comment:
            return jsonify({
                'success': True, 
                'message': 'Comment added successfully',
                'comment': {
                    'id': comment.id,
                    'comment': comment.comment,
                    'user_name': comment.get_user_name(session),
                    'created_at': comment.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                    'is_system_comment': comment.is_system_comment()
                }
            })
        else:
            return jsonify({'error': 'Failed to add comment'}), 500
            
    except Exception as e:
        logger.error(f"Error adding bug comment: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

@app.route('/holidays')
@login_required
@require_permission('holidays.view')
def holidays():
    session = get_db_session()
    holidays = session.query(Holiday).order_by(Holiday.date).all()
    session.close()
    now = datetime.now()
    return render_template('holiday_calendar.html', holidays=holidays, now=now)

@app.route('/holidays/add', methods=['POST'])
@login_required
@require_permission('holidays.add')
def add_holiday():
    name = request.form.get('name')
    date_str = request.form.get('date')
    if not name or not date_str:
        flash('Holiday name and date are required.', 'error')
        return redirect(url_for('holidays'))
    try:
        date_obj = datetime.strptime(date_str, '%Y-%m-%d').date()
    except Exception:
        flash('Invalid date format.', 'error')
        return redirect(url_for('holidays'))
    session = get_db_session()
    if session.query(Holiday).filter_by(date=date_obj).first():
        flash('A holiday already exists for this date.', 'error')
        session.close()
        return redirect(url_for('holidays'))
    holiday = Holiday(name=name, date=date_obj, created_by=str(current_user.id))
    session.add(holiday)
    session.commit()
    session.close()
    flash('Holiday added successfully!', 'success')
    return redirect(url_for('holidays'))

@app.route('/holidays/delete/<int:holiday_id>', methods=['POST'])
@login_required
@require_permission('holidays.delete')
def delete_holiday(holiday_id):
    session = get_db_session()
    holiday = session.query(Holiday).get(holiday_id)
    if not holiday:
        flash('Holiday not found.', 'error')
        session.close()
        return redirect(url_for('holidays'))
    session.delete(holiday)
    session.commit()
    session.close()
    flash('Holiday removed successfully!', 'success')
    return redirect(url_for('holidays'))


# NEW: Visitor & Meeting Management Routes

@app.route('/visitors')
@login_required
@require_permission('visitors')
def visitors():
    """Visitor management dashboard"""
    session = get_db_session()
    try:
        # Get filter parameters
        date_filter = request.args.get('date', '')
        status_filter = request.args.get('status', 'all')
        search_query = request.args.get('search', '')
        page = int(request.args.get('page', 1))
        per_page = 20
        
        # Build query
        query = session.query(Visitor)
        
        # Apply filters
        if date_filter:
            try:
                filter_date = datetime.strptime(date_filter, '%Y-%m-%d').date()
                query = query.filter(Visitor.visit_date == filter_date)
            except ValueError:
                pass
        
        if status_filter != 'all':
            query = query.filter(Visitor.status == status_filter)
        
        if search_query:
            search_term = f'%{search_query}%'
            query = query.filter(
                or_(
                    Visitor.visitor_name.ilike(search_term),
                    Visitor.visitor_company.ilike(search_term),
                    Visitor.meeting_with.ilike(search_term),
                    Visitor.purpose.ilike(search_term)
                )
            )
        
        # Get total count for pagination
        total = query.count()
        
        # Apply pagination
        visitors_list = query.order_by(Visitor.visit_date.desc(), Visitor.created_at.desc()).offset((page - 1) * per_page).limit(per_page).all()
        
        # Calculate pagination info
        total_pages = (total + per_page - 1) // per_page
        
        # Get today's statistics
        today = date.today()
        today_visitors = session.query(Visitor).filter(Visitor.visit_date == today).count()
        today_arrived = session.query(Visitor).filter(
            Visitor.visit_date == today,
            Visitor.status == 'arrived'
        ).count()
        today_expected = session.query(Visitor).filter(
            Visitor.visit_date == today,
            Visitor.status == 'expected'
        ).count()
        
        # Pagination helper class
        class PaginationHelper:
            def __init__(self, page, per_page, total, items):
                self.page = page
                self.per_page = per_page
                self.total = total
                self.items = items
                self.pages = (total + per_page - 1) // per_page
            
            def iter_pages(self, left_edge=2, left_current=2, right_current=3, right_edge=2):
                last = 0
                for num in range(1, self.pages + 1):
                    if num <= left_edge or (num > self.page - left_current - 1 and num < self.page + right_current) or num > self.pages - right_edge:
                        if last + 1 != num:
                            yield None
                        yield num
                        last = num
        
        pagination = PaginationHelper(page, per_page, total, visitors_list)
        
        return render_template('visitors.html', 
                             visitors=visitors_list,
                             pagination=pagination,
                             date_filter=date_filter,
                             status_filter=status_filter,
                             search_query=search_query,
                             today_stats={
                                 'total': today_visitors,
                                 'arrived': today_arrived,
                                 'expected': today_expected
                             })
    except Exception as e:
        logger.error(f"Error in visitors route: {str(e)}")
        flash('An error occurred while loading visitors.', 'error')
        return redirect(url_for('dashboard'))
    finally:
        session.close()

@app.route('/visitors/add', methods=['GET', 'POST'])
@login_required
@require_permission('visitors.add')
def add_visitor():
    """Add new visitor"""
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Get form data
            visitor_name = request.form.get('visitor_name', '').strip()
            visitor_email = request.form.get('visitor_email', '').strip()
            visitor_phone = request.form.get('visitor_phone', '').strip()
            visitor_company = request.form.get('visitor_company', '').strip()
            visitor_designation = request.form.get('visitor_designation', '').strip()
            purpose = request.form.get('purpose', '').strip()
            meeting_with = request.form.get('meeting_with', '').strip()
            department = request.form.get('department', '').strip()
            expected_arrival_str = request.form.get('expected_arrival', '').strip()
            visit_date_str = request.form.get('visit_date', '').strip()
            notes = request.form.get('notes', '').strip()
            special_requirements = request.form.get('special_requirements', '').strip()
            
            # Validation
            if not visitor_name:
                flash('Visitor name is required.', 'error')
                return render_template('add_visitor.html')
            
            if not purpose:
                flash('Purpose of visit is required.', 'error')
                return render_template('add_visitor.html')
            
            # Parse dates
            expected_arrival = None
            if expected_arrival_str:
                try:
                    expected_arrival = datetime.strptime(expected_arrival_str, '%Y-%m-%dT%H:%M')
                except ValueError:
                    flash('Invalid expected arrival time format.', 'error')
                    return render_template('add_visitor.html')
            
            visit_date = date.today()
            if visit_date_str:
                try:
                    visit_date = datetime.strptime(visit_date_str, '%Y-%m-%d').date()
                except ValueError:
                    flash('Invalid visit date format.', 'error')
                    return render_template('add_visitor.html')
            
            # Create visitor
            visitor = Visitor(
                visitor_name=visitor_name,
                visitor_email=visitor_email,
                visitor_phone=visitor_phone,
                visitor_company=visitor_company,
                visitor_designation=visitor_designation,
                purpose=purpose,
                meeting_with=meeting_with,
                department=department,
                expected_arrival=expected_arrival,
                visit_date=visit_date,
                notes=notes,
                special_requirements=special_requirements,
                registered_by=current_user.discord_id,
                status='expected'
            )
            
            session.add(visitor)
            session.commit()
            
            # Create audit log
            create_smart_audit_log(
                session=session,
                user_id=current_user.discord_id,
                action_type='create',
                resource_type='visitor',
                resource_id=str(visitor.id),
                changes_summary=f"Registered visitor: {visitor_name}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent'),
                request_method=request.method,
                request_url=request.url
            )
            
            flash(f'Visitor {visitor_name} registered successfully!', 'success')
            return redirect(url_for('visitors'))
            
        except Exception as e:
            session.rollback()
            logger.error(f"Error adding visitor: {str(e)}")
            flash('An error occurred while registering visitor.', 'error')
            return render_template('add_visitor.html')
        finally:
            session.close()
    
    return render_template('add_visitor.html')

@app.route('/api/visitors/<int:visitor_id>/arrival', methods=['POST'])
@login_required
@require_permission('visitors.arrival')
def mark_visitor_arrival(visitor_id):
    """Mark visitor as arrived"""
    session = get_db_session()
    try:
        visitor = session.get(Visitor, visitor_id)
        if not visitor:
            return jsonify({'error': 'Visitor not found'}), 404
        
        if visitor.status == 'arrived':
            return jsonify({'error': 'Visitor is already marked as arrived'}), 400
        
        # Update visitor status
        visitor.status = 'arrived'
        visitor.actual_arrival = get_ist_now()
        session.commit()
        
        # Create audit log
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='visitor',
            resource_id=str(visitor_id),
            changes_summary=f"Marked visitor {visitor.visitor_name} as arrived",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({
            'success': True,
            'message': f'{visitor.visitor_name} marked as arrived',
            'arrival_time': visitor.actual_arrival.strftime('%H:%M:%S')
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error marking visitor arrival: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

@app.route('/api/visitors/<int:visitor_id>/departure', methods=['POST'])
@login_required
@require_permission('visitors.departure')
def mark_visitor_departure(visitor_id):
    """Mark visitor as departed"""
    session = get_db_session()
    try:
        visitor = session.get(Visitor, visitor_id)
        if not visitor:
            return jsonify({'error': 'Visitor not found'}), 404
        
        if visitor.status == 'departed':
            return jsonify({'error': 'Visitor is already marked as departed'}), 400
        
        if visitor.status != 'arrived':
            return jsonify({'error': 'Visitor must be marked as arrived first'}), 400
        
        # Update visitor status
        visitor.status = 'departed'
        visitor.departure_time = get_ist_now()
        session.commit()
        
        # Create audit log
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='visitor',
            resource_id=str(visitor_id),
            changes_summary=f"Marked visitor {visitor.visitor_name} as departed",
            ip_address=request.remote_addr,
            user_agent=request.headers.get('User-Agent'),
            request_method=request.method,
            request_url=request.url
        )
        
        return jsonify({
            'success': True,
            'message': f'{visitor.visitor_name} marked as departed',
            'departure_time': visitor.departure_time.strftime('%H:%M:%S'),
            'duration': visitor.get_visit_duration()
        })
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error marking visitor departure: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

# Meeting Management Routes
@app.route('/meetings')
@login_required
@require_permission('meetings')
def meetings():
    """Meeting list dashboard"""
    session = get_db_session()
    try:
        # Get filter parameters
        status_filter = request.args.get('status', 'all')
        search = request.args.get('search', '').strip()
        
        # Build query
        query = session.query(Meeting)
        
        # Apply filters
        if status_filter != 'all':
            query = query.filter(Meeting.status == status_filter)
        
        if search:
            search_term = f'%{search}%'
            query = query.filter(
                or_(
                    Meeting.title.ilike(search_term),
                    Meeting.description.ilike(search_term),
                    Meeting.location.ilike(search_term)
                )
            )
        
        # Get meetings ordered by date
        meetings_list = query.order_by(Meeting.meeting_date.desc(), Meeting.start_time.desc()).all()
        
        # Add organizer names to meetings
        for meeting in meetings_list:
            meeting.organizer_name = meeting.get_organizer_name(session)
        
        # Get today's stats
        today = date.today()
        today_meetings = session.query(Meeting).filter(Meeting.meeting_date == today).count()
        upcoming_meetings = session.query(Meeting).filter(
            Meeting.meeting_date >= today, 
            Meeting.status == 'scheduled'
        ).count()
        
        return render_template('meetings.html', 
                             meetings=meetings_list,
                             status_filter=status_filter,
                             search=search,
                             stats={
                                 'today': today_meetings,
                                 'upcoming': upcoming_meetings,
                                 'total': len(meetings_list)
                             })
    except Exception as e:
        logger.error(f"Error loading meetings: {str(e)}")
        flash('Error loading meetings.', 'error')
        return redirect(url_for('dashboard'))
    finally:
        session.close()

@app.route('/meetings/add', methods=['GET', 'POST'])
@login_required
@require_permission('meetings.add')
def add_meeting():
    """Add new meeting"""
    if request.method == 'POST':
        session = get_db_session()
        try:
            # Get form data
            title = request.form.get('title', '').strip()
            description = request.form.get('description', '').strip()
            meeting_date_str = request.form.get('meeting_date', '').strip()
            start_time_str = request.form.get('start_time', '').strip()
            end_time_str = request.form.get('end_time', '').strip()
            location = request.form.get('location', '').strip()
            
            # Validation
            if not title:
                flash('Meeting title is required.', 'error')
                return render_template('add_meeting.html')
            
            if not meeting_date_str or not start_time_str or not end_time_str:
                flash('Date and times are required.', 'error')
                return render_template('add_meeting.html')
            
            # Parse date and times
            try:
                meeting_date = datetime.strptime(meeting_date_str, '%Y-%m-%d').date()
                start_time = datetime.strptime(f"{meeting_date_str}T{start_time_str}", '%Y-%m-%dT%H:%M')
                end_time = datetime.strptime(f"{meeting_date_str}T{end_time_str}", '%Y-%m-%dT%H:%M')
            except ValueError:
                flash('Invalid date or time format.', 'error')
                return render_template('add_meeting.html')
            
            if start_time >= end_time:
                flash('End time must be after start time.', 'error')
                return render_template('add_meeting.html')
            
            # Create meeting
            meeting = Meeting(
                title=title,
                description=description,
                meeting_date=meeting_date,
                start_time=start_time,
                end_time=end_time,
                location=location,
                organizer_id=current_user.discord_id
            )
            
            session.add(meeting)
            session.commit()
            
            # Create audit log
            create_smart_audit_log(
                session=session,
                user_id=current_user.discord_id,
                action_type='create',
                resource_type='meeting',
                resource_id=str(meeting.id),
                changes_summary=f"Created meeting: {title}",
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent')
            )
            
            flash(f'Meeting "{title}" created successfully!', 'success')
            return redirect(url_for('meetings'))
            
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating meeting: {str(e)}")
            flash('Error creating meeting.', 'error')
        finally:
            session.close()
    
    return render_template('add_meeting.html')

@app.route('/api/meetings/<int:meeting_id>/status', methods=['POST'])
@login_required
@require_permission('meetings.update')
def update_meeting_status(meeting_id):
    """Update meeting status"""
    session = get_db_session()
    try:
        meeting = session.get(Meeting, meeting_id)
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404
        
        new_status = request.json.get('status')
        if new_status not in ['scheduled', 'completed', 'cancelled']:
            return jsonify({'error': 'Invalid status'}), 400
        
        old_status = meeting.status
        meeting.status = new_status
        session.commit()
        
        # Create audit log
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id,
            action_type='update',
            resource_type='meeting',
            resource_id=str(meeting_id),
            changes_summary=f"Changed meeting status from {old_status} to {new_status}",
            ip_address=request.remote_addr
        )
        
        return jsonify({'success': True, 'message': f'Meeting status updated to {new_status}'})
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error updating meeting status: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()

@app.route('/api/meetings/<int:meeting_id>', methods=['DELETE'])
@login_required
@require_permission('meetings.delete')
def delete_meeting(meeting_id):
    """Delete meeting"""
    session = get_db_session()
    try:
        meeting = session.get(Meeting, meeting_id)
        if not meeting:
            return jsonify({'error': 'Meeting not found'}), 404
        
        # Check if user can delete (organizer or admin)
        if meeting.organizer_id != current_user.discord_id and not current_user.can_access_feature('admin_panel'):
            return jsonify({'error': 'Permission denied'}), 403
        
        title = meeting.title
        session.delete(meeting)
        session.commit()
        
        # Create audit log
        create_smart_audit_log(
            session=session,
            user_id=current_user.discord_id,
            action_type='delete',
            resource_type='meeting',
            resource_id=str(meeting_id),
            changes_summary=f"Deleted meeting: {title}",
            ip_address=request.remote_addr
        )
        
        return jsonify({'success': True, 'message': f'Meeting "{title}" deleted'})
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error deleting meeting: {str(e)}")
        return jsonify({'error': 'Internal server error'}), 500
    finally:
        session.close()


@app.route('/api/visitors/current-count', methods=['GET'])
@login_required
@require_permission('visitors')
def current_visitors_count():
    """Get count of visitors currently in the building"""
    session = get_db_session()
    try:
        today = date.today()
        
        # Count visitors who arrived today but haven't departed
        current_count = session.query(Visitor).filter(
            Visitor.visit_date == today,
            Visitor.status == 'arrived'
        ).count()
        
        return jsonify({'count': current_count})
        
    except Exception as e:
        logger.error(f"Error getting current visitors count: {str(e)}")
        return jsonify({'count': 0})
    finally:
        session.close()


# =============================================================================
# ZKTeco API Integration for Automatic Attendance Sync
# =============================================================================

class ZKTecoAPIClient:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.password = password
        self.token = None
        self.token_expires = None
        self.session = requests.Session()
        self.session.timeout = 30  # 30 second timeout
        
    def authenticate(self) -> bool:
        try:
            auth_url = f"{self.base_url}/api-token-auth/"
            auth_data = {
                'username': self.username,
                'password': self.password
            }
            
            logger.info(f"Authenticating with ZKTeco API at {auth_url}")
            response = self.session.post(auth_url, json=auth_data)
            response.raise_for_status()
            
            token_data = response.json()
            self.token = token_data.get('token')
            
            if self.token:
                # Set authorization header for future requests
                self.session.headers.update({
                    'Authorization': f'Token {self.token}',
                    'Content-Type': 'application/json'
                })
                self.token_expires = datetime.now() + timedelta(hours=24) 
                logger.info("ZKTeco API authentication successful")
                return True
            else:
                logger.error("No token received from ZKTeco API")
                return False
                
        except requests.exceptions.RequestException as e:
            logger.error(f"ZKTeco API authentication failed: {str(e)}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error during ZKTeco authentication: {str(e)}")
            return False
    
    def is_token_valid(self) -> bool:
        """Check if current token is still valid"""
        return (self.token is not None and 
                self.token_expires is not None and 
                datetime.now() < self.token_expires)
    
    def ensure_authenticated(self) -> bool:
        """Ensure we have a valid token, re-authenticate if needed"""
        if not self.is_token_valid():
            return self.authenticate()
        return True
    
    def fetch_employees(self) -> Optional[List[Dict]]:
        call_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        logger.info(f"🔄 [API CALL] fetch_employees() called at {call_time}")
        
        try:
            if not self.ensure_authenticated():
                logger.error("Cannot fetch employees: authentication failed")
                return None
            
            employees_url = f"{self.base_url}/personnel/api/employees/"
            
            logger.info(f"📡 [API REQUEST] GET {employees_url}")
            start_time = datetime.now()
            response = self.session.get(employees_url)
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            response.raise_for_status()
            logger.info(f"✅ [API RESPONSE] Status: {response.status_code}, Duration: {duration:.2f}s")
            
            data = response.json()
            if 'data' in data:
                employees = data['data']
            else:
                employees = data.get('results', data) if isinstance(data, dict) else data

            logger.info(f"📊 [API DATA] Fetched {len(employees)} employees from ZKTeco API")
            logger.debug(f"🔍 [DEBUG] Employee data: {employees}")
            return employees
            
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ [API ERROR] Failed to fetch ZKTeco employees: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"❌ [UNEXPECTED ERROR] Error fetching ZKTeco employees: {str(e)}")
            return None
    
    def fetch_transactions(self, limit: int = 1000) -> Optional[List[Dict]]:
        try:
            if not self.ensure_authenticated():
                return None

            # Get last 24 hours of data
            end_time = datetime.now()
            start_time = end_time - timedelta(days=1)
            
            url = f"{self.base_url}/iclock/api/transactions/"
            params = {
            'limit': limit,
            'start_time': start_time.strftime('%Y-%m-%dT%H:%M:%S'),
            'end_time': end_time.strftime('%Y-%m-%dT%H:%M:%S')
            }
    
            query_params = f"?page_size={params.get('limit',0)}&start_time={params.get('start_time')}"
            url+=query_params
            response = self.session.get(url)
            response.raise_for_status()
            
            data = response.json()
            if 'data' in data:
                return data['data']
            else:
                return data.get('results', data) if isinstance(data, dict) else data
                
        except Exception as e:
            logger.error(f"Failed to fetch transactions: {e}")
            return None
class ZKTecoDataProcessor:
    def __init__(self):
        self.employee_cache = {}  

    def _save_punch_log(self, session, transaction: Dict, user: Optional[User], punch_time: datetime) -> None:
        try:
            user = session.merge(user) if user else None
            external_id = transaction.get('id')
            existing = None
            if external_id is not None:
                existing = session.query(ZKTecoPunchLog).filter_by(external_id=external_id).first()
            if existing is None:
                # Parse upload_time (fallback to punch_time)
                upload_time_str = transaction.get('upload_time')
                

                upload_dt = self.parse_punch_time(upload_time_str) if upload_time_str else punch_time
                log = ZKTecoPunchLog(
                    external_id=external_id if isinstance(external_id, int) else None,
                    emp_code=str(transaction.get('emp_code', '')).strip(),
                    punch_time=punch_time,
                    punch_state=str(transaction.get('punch_state')) if transaction.get('punch_state') is not None else None,
                    device_id=str(transaction.get('terminal')) if transaction.get('terminal') is not None else None,
                    terminal_sn=transaction.get('terminal_sn'),
                    terminal_alias=transaction.get('terminal_alias'),
                    area_alias=transaction.get('area_alias'),
                    upload_time=upload_dt,
                    status=str(transaction.get('sync_status')) if transaction.get('sync_status') is not None else None,
                    processed=False,
                    user_id=user.discord_id if user else None,
                    raw_data=json.dumps(transaction)
                )
                session.add(log)
            else:
                # Update link to user and leave other data intact
                if user and not existing.user_id:
                    existing.user_id = user.discord_id
        except Exception as e:
            logger.error(f"Failed to save punch log: {e}")
    
    def find_user_by_emp_code(self, session, emp_code: str) -> Optional[User]:
        """Find user by employee_id (direct match with emp_code)"""
        if emp_code in self.employee_cache:
            return self.employee_cache[emp_code]
        
        # Direct match: emp_code == employee_id
        user = session.query(User).filter(
            User.employee_id == emp_code,
            User.is_active == True
        ).first()
        
        if user:
            self.employee_cache[emp_code] = user
        
        return user
    
    def parse_punch_time(self, punch_time_str: str) -> Optional[datetime]:
        """Parse punch time string to datetime"""
        formats = ['%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%dT%H:%M:%SZ']
        
        for fmt in formats:
            try:
                dt = datetime.strptime(punch_time_str, fmt)
                # Localize to IST if naive (ZKTeco returns local time, e.g., Jaipur)
                try:
                    from utils.timezone import IST
                    if dt.tzinfo is None:
                        dt = IST.localize(dt)
                except Exception:
                    # Fallback: return as-is if timezone utils not available
                    pass
                return dt
            except ValueError:
                continue
        return None
    
    def merge_with_attendance(self, session, transactions: List[Dict]) -> Dict[str, int]:
        """Merge ZKTeco transactions with HRMS attendance"""
        stats = {
            'total_transactions': len(transactions),
            'processed_transactions': 0,
            'attendance_records_created': 0,
            'attendance_records_updated': 0,
            'user_not_found': 0,
            'errors': 0,
            'fallback_filled': 0
        }
        # Track earliest and latest punches per user per day, separated by punch state
        daily_bounds: Dict[Tuple[str, date], Dict[str, Dict[str, datetime]]] = {}
        # Track per-user per-day transaction sequence counts
        daily_transaction_counts: Dict[Tuple[str, date], int] = {}
        # Process transactions chronologically by punch_time
        transactions_sorted = sorted(transactions, key=lambda t: t.get('punch_time', ''))
        
        for transaction in transactions_sorted:
            try:
                emp_code = str(transaction.get('emp_code', '')).strip()
                punch_time_str = transaction.get('punch_time', '')
                punch_state = int(transaction.get('punch_state', 0))

                if not emp_code or not punch_time_str:
                    stats['errors'] += 1
                    continue
                
                # Parse time
                punch_time = self.parse_punch_time(punch_time_str)
                if not punch_time:
                    stats['errors'] += 1
                    continue
                
                # Find user
                user = self.find_user_by_emp_code(session, emp_code)
                # Save punch log regardless of whether the user is found, so we retain raw data
                user = session.merge(user)
                self._save_punch_log(session, transaction, user, punch_time)
                if not user:
                    stats['user_not_found'] += 1
                    continue
                user=session.merge(user)
                
                # Get/create attendance record
                attendance_date = punch_time.date()
                attendance = session.query(Attendance).filter_by(
                    user_id=user.discord_id,
                    date=attendance_date
                ).first()
                
                if not attendance:
                    attendance = Attendance(user_id=user.discord_id, date=attendance_date)
                    session.add(attendance)
                    stats['attendance_records_created'] += 1
                else:
                    stats['attendance_records_updated'] += 1
                
                # Determine whether this punch should be treated as check-in or check-out
                key = (user.discord_id, attendance_date)
                if key not in daily_bounds:
                    daily_bounds[key] = {'checkin': {}, 'checkout': {}}
                transaction_index_for_day = daily_transaction_counts.get(key, 0)

                is_checkout = False
                # Force check-out if machine reports punch_state = 1
                if punch_state == 1:
                    is_checkout = True
                else:
                    # First transaction of the day -> check-in
                    if transaction_index_for_day == 0:
                        is_checkout = False
                    else:
                        # Second+ transactions: after 4 PM -> check-out, else check-in
                        is_checkout = punch_time.hour >= 12

                # Apply determined action with check-in protection
                if is_checkout:
                    if not attendance.check_out or punch_time > attendance.check_out:
                        attendance.check_out = punch_time
                else:
                    # Keep first check-in; only update if new time is earlier AND after 4 PM
                    if not attendance.check_in or (punch_time < attendance.check_in and punch_time.hour >= 12):
                        attendance.check_in = punch_time

                # Track bounds for fallback based on determined action
                if not is_checkout:  # treated as check-in
                    if 'first' not in daily_bounds[key]['checkin'] or punch_time < daily_bounds[key]['checkin']['first']:
                        daily_bounds[key]['checkin']['first'] = punch_time
                    if 'last' not in daily_bounds[key]['checkin'] or punch_time > daily_bounds[key]['checkin']['last']:
                        daily_bounds[key]['checkin']['last'] = punch_time
                else:  # treated as check-out
                    if 'first' not in daily_bounds[key]['checkout'] or punch_time < daily_bounds[key]['checkout']['first']:
                        daily_bounds[key]['checkout']['first'] = punch_time
                    if 'last' not in daily_bounds[key]['checkout'] or punch_time > daily_bounds[key]['checkout']['last']:
                        daily_bounds[key]['checkout']['last'] = punch_time

                # Increment daily transaction count for this user and date
                daily_transaction_counts[key] = transaction_index_for_day + 1
                
                # Calculate hours
                if attendance.check_in and attendance.check_out:
                    duration = attendance.check_out - attendance.check_in
                    attendance.total_hours = round(duration.total_seconds() / 3600, 2)
                
                attendance.updated_at = get_ist_now()
                stats['processed_transactions'] += 1
                
            except Exception as e:
                logger.error(f"Error processing transaction: {e}")
                stats['errors'] += 1
        
        # Fallback: Only use check-in punches for check-in and check-out punches for check-out
        for (discord_user_id, day), bounds in daily_bounds.items():
            try:
                attendance = session.query(Attendance).filter_by(
                    user_id=discord_user_id,
                    date=day
                ).first()
                if not attendance:
                    continue
                changed = False
                
                # Only set check_in from check-in punches (state 0)
                if attendance.check_in is None and bounds['checkin'].get('first') is not None:
                    attendance.check_in = bounds['checkin']['first']
                    changed = True
                
                # Only set check_out from check-out punches (state 1)
                if attendance.check_out is None and bounds['checkout'].get('last') is not None and (
                    attendance.check_in is None or bounds['checkout']['last'] > attendance.check_in
                ):
                    attendance.check_out = bounds['checkout']['last']
                    changed = True
                if changed and attendance.check_in and attendance.check_out:
                    duration = attendance.check_out - attendance.check_in
                    attendance.total_hours = round(duration.total_seconds() / 3600, 2)
                    attendance.updated_at = get_ist_now()
                    stats['fallback_filled'] += 1
            except Exception as e:
                logger.error(f"Attendance fallback adjustment failed for user {discord_user_id} on {day}: {e}")

        try:
            session.commit()
        except Exception as e:
            logger.error(f"Error committing: {e}")
            session.rollback()
            
        return stats
    
class ZKTecoScheduler:
    """Simplified background scheduler for ZKTeco API polling"""
    
    def __init__(self, api_client: ZKTecoAPIClient, poll_interval: int = 60):
        """Initialize scheduler"""
        self.api_client = api_client
        self.poll_interval = poll_interval
        self.running = False
        self.thread = None
        self.processor = ZKTecoDataProcessor()
        
    def start(self):
        """Start the background polling thread"""
        if self.running:
            logger.warning("ZKTeco scheduler is already running")
            return
            
        self.running = True
        self.thread = threading.Thread(target=self._poll_loop, daemon=True)
        self.thread.start()
        logger.info(f"ZKTeco scheduler started with {self.poll_interval}s interval")
    
    def stop(self):
        """Stop the background polling thread"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        logger.info("ZKTeco scheduler stopped")
    
    def _poll_loop(self):
        """Main polling loop (runs in background thread)"""
        sync_count = 0
        start_time = datetime.now()
        
        logger.info(f"🔄 [SCHEDULER] ZKTeco polling loop started at {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"⏱️ [SCHEDULER] Poll interval: {self.poll_interval} seconds")
        logger.info(f"💤 [SCHEDULER] Waiting {self.poll_interval} seconds before first sync...")
        
        # Wait for the first interval before starting to sync
        time.sleep(self.poll_interval)
        
        while self.running:
            try:
                cycle_start = datetime.now()
                logger.info(f"🔄 [SYNC CYCLE #{sync_count + 1}] Starting at {cycle_start.strftime('%H:%M:%S')}")
                
                # Sync transaction data
                self._sync_data()
                sync_count += 1
                
                cycle_end = datetime.now()
                cycle_duration = (cycle_end - cycle_start).total_seconds()
                total_runtime = (cycle_end - start_time).total_seconds()
                
                logger.info(f"✅ [SYNC CYCLE #{sync_count}] Completed in {cycle_duration:.2f}s | Total runtime: {total_runtime:.1f}s")
                logger.info(f"💤 [SCHEDULER] Sleeping for {self.poll_interval} seconds...")
                    
            except Exception as e:
                logger.error(f"❌ [SYNC ERROR] Error in ZKTeco sync loop cycle #{sync_count + 1}: {str(e)}")
            
            # Sleep for the polling interval
            time.sleep(self.poll_interval)
    
    def _sync_data(self):
        """Sync attendance data from ZKTeco API"""
        logger.info(f"📊 [TRANSACTION SYNC] Starting attendance data synchronization...")
        session = get_db_session()
        try:
            # Fetch transactions from ZKTeco API
            transactions = self.api_client.fetch_transactions()
            if not transactions:
                logger.info("📊 [TRANSACTION SYNC] No transactions fetched from ZKTeco API")
                return
            
            # Merge transactions with existing attendance system
            attendance_stats = self.processor.merge_with_attendance(session, transactions)
            
            # Log detailed summary
            logger.info(f"📊 [TRANSACTION SYNC] Processing results:")
            logger.info(f"  📈 Total transactions: {attendance_stats.get('total_transactions', 0)}")
            logger.info(f"  ✅ Processed: {attendance_stats.get('processed_transactions', 0)}")
            logger.info(f"  🆕 Created records: {attendance_stats.get('attendance_records_created', 0)}")
            logger.info(f"  🔄 Updated records: {attendance_stats.get('attendance_records_updated', 0)}")
            logger.info(f"  🔀 Duplicates: {attendance_stats.get('duplicate_transactions', 0)}")
            logger.info(f"  👤 User not found: {attendance_stats.get('user_not_found', 0)}")
            logger.info(f"  ❌ Errors: {attendance_stats.get('errors', 0)}")
            
            if attendance_stats['processed_transactions'] > 0:
                logger.info(f"✅ [TRANSACTION SYNC] Successfully processed {attendance_stats['processed_transactions']} transactions")
            else:
                logger.warning(f"⚠️ [TRANSACTION SYNC] No transactions were processed")
            
        except Exception as e:
            logger.error(f"❌ [TRANSACTION SYNC ERROR] Error syncing attendance data: {e}")
        finally:
            session.close()


# =============================================================================
# ZKTeco Configuration and Initialization
# =============================================================================

# ZKTeco API Configuration (easily configurable)
ZKTECO_CONFIG = {
    'BASE_URL': 'https://hrms.motionmodexys.com',
    'USERNAME': os.getenv('ZKTECO_USERNAME', 'admin'),  # Change this
    'PASSWORD': os.getenv('ZKTECO_PASSWORD', 'admin'),  # Change this
    'POLL_INTERVAL': int(os.getenv('ZKTECO_POLL_INTERVAL', '60')),  # 60 seconds default
    'ENABLED': os.getenv('ZKTECO_ENABLED', 'true').lower() == 'true'
}

# Global ZKTeco scheduler instance
zkteco_scheduler = None

def initialize_zkteco_sync():
    """Initialize ZKTeco API synchronization"""
    global zkteco_scheduler
    
    if not ZKTECO_CONFIG['ENABLED']:
        logger.info("ZKTeco sync is disabled")
        return
    
    if not ZKTECO_CONFIG['USERNAME'] or not ZKTECO_CONFIG['PASSWORD']:
        logger.warning("ZKTeco credentials not configured, sync disabled")
        return
    
    try:
        # Create API client
        api_client = ZKTecoAPIClient(
            base_url=ZKTECO_CONFIG['BASE_URL'],
            username=ZKTECO_CONFIG['USERNAME'],
            password=ZKTECO_CONFIG['PASSWORD']
        )
        
        # Test authentication
        if not api_client.authenticate():
            logger.error("Failed to authenticate with ZKTeco API, sync disabled")
            return
        
        # Create and start scheduler
        zkteco_scheduler = ZKTecoScheduler(
            api_client=api_client,
            poll_interval=ZKTECO_CONFIG['POLL_INTERVAL']
        )
        zkteco_scheduler.start()
        
        logger.info("ZKTeco attendance sync initialized successfully")
        
    except Exception as e:
        logger.error(f"Failed to initialize ZKTeco sync: {str(e)}")

def shutdown_zkteco_sync():
    """Shutdown ZKTeco synchronization"""
    global zkteco_scheduler
    if zkteco_scheduler:
        zkteco_scheduler.stop()
        zkteco_scheduler = None

# =============================================================================
# ZKTeco Monitoring and Debugging Endpoints
# =============================================================================

@app.route('/api/zkteco/status', methods=['GET'])
@login_required
@require_permission('admin')
def zkteco_status():
    """Get ZKTeco sync status and statistics (admin only)"""
    try:
        global zkteco_scheduler
        
        session = get_db_session()
        try:
            # Get basic status
            status = {
                'enabled': ZKTECO_CONFIG['ENABLED'],
                'scheduler_running': zkteco_scheduler is not None and zkteco_scheduler.running,
                'poll_interval': ZKTECO_CONFIG['POLL_INTERVAL'],
                'base_url': ZKTECO_CONFIG['BASE_URL'],
                'username': ZKTECO_CONFIG['USERNAME'],
                'last_sync_time': None,
                'api_reachable': False,
                'authenticated': False
            }
            
            # Test API connectivity
            if ZKTECO_CONFIG['ENABLED']:
                try:
                    api_client = ZKTecoAPIClient(
                        base_url=ZKTECO_CONFIG['BASE_URL'],
                        username=ZKTECO_CONFIG['USERNAME'],
                        password=ZKTECO_CONFIG['PASSWORD']
                    )
                    status['api_reachable'] = True
                    status['authenticated'] = api_client.authenticate()
                except Exception as e:
                    status['api_error'] = str(e)
            
            # Get punch logs statistics
            total_punch_logs = session.query(ZKTecoPunchLog).count()
            processed_logs = session.query(ZKTecoPunchLog).filter_by(processed=True).count()
            unprocessed_logs = session.query(ZKTecoPunchLog).filter_by(processed=False).count()
            
            # Get recent punch logs
            recent_logs = session.query(ZKTecoPunchLog).order_by(
                ZKTecoPunchLog.created_at.desc()
            ).limit(5).all()
            
            # Get today's statistics
            today = date.today()
            todays_logs = session.query(ZKTecoPunchLog).filter(
                func.date(ZKTecoPunchLog.punch_time) == today
            ).count()
            
            # Get attendance records created today
            todays_attendance = session.query(Attendance).filter_by(date=today).count()
            
            status.update({
                'punch_logs': {
                    'total': total_punch_logs,
                    'processed': processed_logs,
                    'unprocessed': unprocessed_logs,
                    'today': todays_logs
                },
                'attendance_records_today': todays_attendance,
                'recent_logs': [
                    {
                        'emp_code': log.emp_code,
                        'punch_time': log.punch_time.strftime('%Y-%m-%d %H:%M:%S'),
                        'status': log.status,
                        'processed': log.processed,
                        'user_id': log.user_id,
                        'error': log.error_message
                    } for log in recent_logs
                ]
            })
            
            # Get last sync time from most recent log
            if recent_logs:
                status['last_sync_time'] = recent_logs[0].created_at.strftime('%Y-%m-%d %H:%M:%S')
            
            return jsonify(status)
            
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Error getting ZKTeco status: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/zkteco/punch-logs', methods=['GET'])
@login_required
@require_permission('admin')
def get_punch_logs():
    try:
        session = get_db_session()
        try:
            # Get query parameters
            limit = min(int(request.args.get('limit', 50)), 500)  # Max 500 records
            processed_only = request.args.get('processed') == 'true'
            emp_code = request.args.get('emp_code')
            
            # Build query
            query = session.query(ZKTecoPunchLog)
            
            if processed_only:
                query = query.filter_by(processed=True)
            
            if emp_code:
                query = query.filter_by(emp_code=emp_code)
            
            # Get logs
            logs = query.order_by(ZKTecoPunchLog.created_at.desc()).limit(limit).all()
            
            # Format response
            logs_data = []
            for log in logs:
                logs_data.append({
                    'id': log.id,
                    'emp_code': log.emp_code,
                    'punch_time': log.punch_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'status': log.status,
                    'device_id': log.device_id,
                    'processed': log.processed,
                    'user_id': log.user_id,
                    'error_message': log.error_message,
                    'created_at': log.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                    'processed_at': log.processed_at.strftime('%Y-%m-%d %H:%M:%S') if log.processed_at else None,
                    'raw_data': json.loads(log.raw_data) if log.raw_data else None
                })
            
            return jsonify({
                'success': True,
                'count': len(logs_data),
                'logs': logs_data
            })
            
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Error getting punch logs: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/zkteco/sync-now', methods=['POST'])
@login_required
@require_permission('admin')
def manual_zkteco_sync():
    """Manually trigger ZKTeco sync (admin only)"""
    try:
        if not ZKTECO_CONFIG['ENABLED']:
            return jsonify({'error': 'ZKTeco sync is disabled'}), 400
        
        # Create temporary API client for manual sync
        api_client = ZKTecoAPIClient(
            base_url=ZKTECO_CONFIG['BASE_URL'],
            username=ZKTECO_CONFIG['USERNAME'],
            password=ZKTECO_CONFIG['PASSWORD']
        )
        
        if not api_client.authenticate():
            return jsonify({'error': 'Failed to authenticate with ZKTeco API'}), 500
        
        session = get_db_session()
        processor = ZKTecoDataProcessor()
        
        try:
            # Fetch employees and transactions
            employees = api_client.fetch_employees()
            transactions = api_client.fetch_transactions()
            
            # Process employees first
            employee_stats = {}
            if employees:
                employee_stats = processor.sync_employees(session, employees)
            
            # Process transactions
            attendance_stats = {}
            if transactions:
                attendance_stats = processor.merge_with_attendance(session, transactions)
            else:
                return jsonify({
                    'message': 'No transactions fetched', 
                    'employee_stats': employee_stats,
                    'attendance_stats': {},
                    'sample_data': []
                })
            
            return jsonify({
                'message': 'Manual ZKTeco sync completed',
                'employee_stats': employee_stats,
                'attendance_stats': attendance_stats,
                'sample_transactions': transactions[:3] if transactions else [],  # Show first 3 raw transactions
                'sample_employees': employees[:3] if employees else []  # Show first 3 employees
            })
            
        finally:
            session.close()
            
    except Exception as e:
        logger.error(f"Manual ZKTeco sync failed: {str(e)}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    # Initialize ZKTeco sync when app starts
    initialize_zkteco_sync()
    
    try:
        app.run(host='0.0.0.0', port=5000, debug=True)
    finally:
        # Cleanup on shutdown
        shutdown_zkteco_sync()
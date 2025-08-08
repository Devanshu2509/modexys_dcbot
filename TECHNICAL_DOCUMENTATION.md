# Discord Bot HR Portal - Complete Technical Documentation

## Table of Contents
1. [Project Overview](#project-overview)
2. [System Architecture](#system-architecture)
3. [Technology Stack](#technology-stack)
4. [Core Components](#core-components)
5. [Database Schema](#database-schema)
6. [Authentication & Authorization](#authentication--authorization)
7. [Discord Bot Features](#discord-bot-features)
8. [Web Application Features](#web-application-features)
9. [API Endpoints](#api-endpoints)
10. [Configuration & Setup](#configuration--setup)
11. [Deployment Guide](#deployment-guide)
12. [Feature List Summary](#feature-list-summary)

---

## Project Overview

The Discord Bot HR Portal is a comprehensive Human Resources management system that combines a Discord bot with a web application to provide seamless employee management, task tracking, attendance monitoring, and gamification features. The system is designed for software companies and includes advanced features like payroll management, leave tracking, bug reporting, and social activities.

### Key Characteristics
- **Hybrid Architecture**: Discord bot + Web application
- **Role-based Access Control**: Multi-tier permission system
- **Real-time Integration**: Discord notifications + Web interface
- **Scalable Design**: PostgreSQL database with optimized queries
- **Developer Friendly**: Clean code architecture with modular design

---

## System Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Discord Bot   │    │  Web Application│    │   PostgreSQL    │
│                 │    │                 │    │    Database     │
│  • Slash Cmds   │◄──►│  • Flask Routes │◄──►│                 │
│  • Notifications│    │  • Templates    │    │  • User Data    │
│  • Gamification │    │  • API Endpoints│    │  • Tasks/Projects│
│  • Automation   │    │  • Auth System  │    │  • Attendance   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │   Discord API   │
                    │                 │
                    │  • OAuth2       │
                    │  • User Info    │
                    │  • Role Sync    │
                    └─────────────────┘
```

### Component Interaction Flow
1. **User Authentication**: Discord OAuth2 → Web App Login
2. **Role Synchronization**: Discord Roles → Database Roles → Permissions
3. **Data Flow**: Discord Commands → Database → Web Interface
4. **Notifications**: Database Events → Discord Messages + Web Notifications

---

## Technology Stack

### Backend Technologies
- **Python 3.8+**: Core programming language
- **Flask**: Web application framework
- **Discord.py**: Discord bot library
- **SQLAlchemy**: ORM for database operations
- **PostgreSQL**: Primary database (SQLite fallback)
- **Flask-Login**: Authentication management
- **Requests**: HTTP client for Discord API

### Frontend Technologies
- **HTML5/CSS3**: Markup and styling
- **Tailwind CSS**: Utility-first CSS framework
- **JavaScript**: Client-side interactions
- **Jinja2**: Template engine
- **Bootstrap Components**: UI components (legacy support)

### Infrastructure & Tools
- **Git**: Version control
- **Environment Variables**: Configuration management
- **JSON**: Configuration files
- **Logging**: Application monitoring
- **Background Tasks**: Automated processes

---

## Core Components

### 1. Discord Bot (`bot.py`)
**Purpose**: Main Discord bot instance with slash command support

**Key Features**:
- Custom bot class with all intents enabled
- Dynamic cog loading system
- Global interaction checks for disabled commands
- Comprehensive interaction logging
- Settings monitoring for real-time updates
- Slash command only (no prefix commands)

**Core Functions**:
```python
class CustomBot(commands.Bot):
    - setup_hook(): Initialize and sync commands
    - load_extensions(): Load cogs dynamically
    - global_interaction_check(): Permission validation
    - log_interaction(): Database logging
    - on_ready(): Bot initialization
```

### 2. Web Application (`web_app.py`)
**Purpose**: Flask web interface for HR management

**Architecture**:
- **8,315 lines** of comprehensive route handling
- **665+ routes** covering all HR functions
- Template-based UI with component system
- API endpoints for AJAX interactions
- Real-time data synchronization

### 3. Database Models (`models/database.py`)
**Purpose**: SQLAlchemy ORM models and database operations

**Key Models** (4,590 lines total):
- User management and profiles
- Task and project tracking
- Leave and attendance systems
- Payroll and salary management
- Gamification and rewards
- Notifications and logs

### 4. Role Management (`role_management.py`)
**Purpose**: Discord-integrated role and permission system

**Features**:
- Discord role synchronization
- Hierarchical permission levels
- Email domain-based role assignment
- Fallback admin system
- Role validation functions

---

## Database Schema

### Core Tables Overview

#### User Management
```sql
-- Users table (comprehensive employee profiles)
users: id, discord_id, email, name, role, department, join_date, salary, 
       employee_id, phone_number, address_fields, banking_info, 
       government_ids, professional_info, education_details, 
       profile_completion_percentage, wfh_settings

-- Departments (dynamic department management)
departments: id, name, description, head_user_id, is_active, color
```

#### Task & Project Management
```sql
-- Tasks (linked to projects)
tasks: id, title, description, status, assigned_to, created_by, 
       deadline, priority, points, project_id

-- Projects (comprehensive project tracking)
projects: id, name, description, status, start_date, end_date, 
          created_by, project_manager, priority, budget, progress_percentage

-- Project Members (team management)
project_members: id, project_id, user_id, role, joined_at
```

#### Leave & Attendance
```sql
-- Leave Requests (advanced leave management)
leave_requests: id, user_id, start_date, end_date, leave_type, 
                status, reason, half_day, half_day_type

-- User Leave Balances (yearly tracking)
user_leave_balances: id, user_id, year, total_leaves_allocated, 
                     leaves_used, leaves_pending

-- Attendance (daily tracking)
attendance: id, user_id, date, check_in, check_out, total_hours

-- WFH Requests (work from home management)
wfh_requests: id, user_id, reason, request_type, start_date, end_date, status
```

#### Payroll & Salary
```sql
-- Salary Slip Templates
salary_slip_templates: id, template_name, company_name, company_address

-- Employee Salary Details (flexible JSON storage)
employee_salary_details: id, user_id, earnings_data, deductions_data, 
                         gross_earnings, net_salary

-- Salary Slips (generated payslips)
salary_slips: id, user_id, pay_period_month, pay_period_year, 
              earnings_snapshot, deductions_snapshot, net_salary

-- Payroll (legacy support)
payroll: id, user_id, month, year, payroll_data, net_salary, status
```

#### Gamification System
```sql
-- User Points (gamification core)
user_points: id, user_id, points, level

-- Rewards (redeemable items)
rewards: id, name, description, points_required, is_active

-- Reward Redemptions (transaction history)
reward_redemptions: id, user_id, reward_id, points_spent, status, 
                    fulfilled_by, redeemed_at

-- Social Activities (fun interactions)
social_activities: id, name, display_name, emoji, points_cost, category
social_activity_logs: id, activity_id, sender_id, recipient_id, points_spent
```

#### Notifications & Communication
```sql
-- Web Notifications (in-app notifications)
web_notifications: id, user_id, title, message, notification_type, 
                   priority, is_read, action_url

-- Discord Messages (bot message queue)
discord_messages: id, user_id, message_type, title, description, sent

-- Notification Preferences (user settings)
notification_preferences: id, user_id, web_enabled, discord_enabled, 
                          quiet_hours_enabled
```

#### Additional Systems
```sql
-- Bug Reporting (integrated bug tracking)
bug_reports: id, title, description, reporter_id, assigned_to, 
             status, priority, created_at

-- Recruitment (hiring management)
job_openings: id, title, description, requirements, status
job_applications: id, opening_id, applicant_name, email, resume_url

-- Audit Logs (system activity tracking)
interaction_logs: id, user_id, interaction_type, command_name, 
                  timestamp, status

-- Visitor Management
visitors: id, name, company, purpose, host_employee_id, 
          arrival_time, departure_time

-- Meeting Management
meetings: id, title, description, organizer_id, start_time, 
          end_time, location, attendees
```

---

## Authentication & Authorization

### Authentication Flow
1. **Discord OAuth2**: Primary authentication method
2. **Fallback Login**: Username/password for non-Discord users
3. **Role Synchronization**: Discord roles → System roles
4. **Session Management**: Flask-Login integration

### Role Hierarchy
```python
AVAILABLE_ROLES = {
    'admin': {
        'display_name': 'Administrator',
        'level': 10,
        'permissions': ['all']
    },
    'management': {
        'display_name': 'Management',
        'level': 8,
        'permissions': ['manage_employees', 'manage_projects', 'assign_tasks']
    },
    'hr': {
        'display_name': 'Human Resources',
        'level': 7,
        'permissions': ['manage_employees', 'manage_payroll', 'manage_leaves']
    },
    'receptionist': {
        'display_name': 'Receptionist',
        'level': 6,
        'permissions': ['manage_visitors', 'manage_meetings']
    },
    'developer': {
        'display_name': 'Developer',
        'level': 5,
        'permissions': ['view_projects', 'manage_tasks', 'manage_bug_reports']
    },
    'designer': {
        'display_name': 'Designer',
        'level': 5,
        'permissions': ['view_projects', 'manage_tasks']
    },
    'tester': {
        'display_name': 'Tester',
        'level': 5,
        'permissions': ['view_projects', 'create_bug_reports']
    },
    'content_writer': {
        'display_name': 'Content Writer',
        'level': 4,
        'permissions': ['view_projects', 'manage_tasks']
    },
    'employee': {
        'display_name': 'Employee',
        'level': 2,
        'permissions': ['basic_access']
    }
}
```

### Permission System
- **Route-based Permissions**: JSON configuration (`route_permissions.json`)
- **Decorator-based Control**: `@require_permission('route.action')`
- **Template Integration**: Permission checks in Jinja2 templates
- **API Protection**: Role validation for all API endpoints

---

## Discord Bot Features

### Available Cogs (14 modules)

#### 1. **Admin Control** (`admin_control.py`)
- **Purpose**: Bot administration and control
- **Commands**:
  - `/admin_panel` - Admin dashboard
  - `/cog_enable/disable` - Toggle cogs
  - `/command_enable/disable` - Toggle commands
  - `/add_admin/remove_admin` - Admin management
  - `/reload_cog` - Hot reload cogs
  - `/interaction_logs` - View bot usage
  - `/user_activity` - User statistics

#### 2. **Task Manager** (`task_manager.py`)
- **Purpose**: Task creation and management
- **Commands**:
  - `/create_task` - Create new tasks
  - `/assign_task` - Assign tasks to users
  - `/view_tasks` - List tasks with filters
  - `/update_task_status` - Mark progress
  - `/task_details` - Detailed task view
  - `/my_tasks` - Personal task list
  - `/overdue_tasks` - Overdue task alerts

#### 3. **Employee Management** (`employee_management.py`)
- **Purpose**: Employee profile management
- **Commands**:
  - `/create_employee` - New employee profiles
  - `/view_employee` - Employee details
  - `/update_employee` - Profile updates
  - `/list_employees` - Employee directory
  - `/employee_stats` - Employee statistics
  - `/birthday_check` - Birthday notifications

#### 4. **Leave Management** (`leave_management.py`)
- **Purpose**: Leave request processing
- **Commands**:
  - `/request_leave` - Submit leave requests
  - `/approve_leave` - Approve requests (HR)
  - `/reject_leave` - Reject requests (HR)
  - `/view_leaves` - Leave history
  - `/leave_balance` - Check remaining leaves
  - `/leave_calendar` - Team leave calendar

#### 5. **Attendance** (`attendance.py`)
- **Purpose**: Attendance tracking
- **Commands**:
  - `/checkin` - Clock in
  - `/checkout` - Clock out
  - `/attendance_status` - Current status
  - `/attendance_report` - Generate reports
  - `/late_arrivals` - Late arrival tracking
  - `/overtime_log` - Overtime tracking

#### 6. **Gamification** (`gamification.py`)
- **Purpose**: Points and rewards system
- **Commands**:
  - `/points` - Check point balance
  - `/leaderboard` - Point rankings
  - `/redeem_reward` - Redeem rewards
  - `/available_rewards` - Browse rewards
  - `/give_points` - Award points (admin)
  - `/level_up` - Level progression
  - `/achievements` - Achievement system

#### 7. **Project Tracker** (`project_tracker.py`)
- **Purpose**: Project management
- **Commands**:
  - `/create_project` - New projects
  - `/view_project` - Project details
  - `/project_progress` - Progress tracking
  - `/assign_project_member` - Team assignment
  - `/project_timeline` - Timeline view
  - `/project_reports` - Status reports

#### 8. **Payroll** (`payroll.py`)
- **Purpose**: Payroll management
- **Commands**:
  - `/salary_info` - Salary details
  - `/payroll_status` - Payment status
  - `/generate_payslip` - Generate payslips
  - `/payroll_summary` - Monthly summaries
  - `/tax_calculations` - Tax information

#### 9. **Celebrations** (`celebrations.py`)
- **Purpose**: Employee celebrations
- **Commands**:
  - `/birthday_wishes` - Birthday celebrations
  - `/work_anniversary` - Anniversary wishes
  - `/achievement_celebration` - Achievement recognition
  - `/holiday_greetings` - Holiday messages
  - `/milestone_celebration` - Company milestones

#### 10. **Welcome** (`welcome.py`)
- **Purpose**: New member onboarding
- **Commands**:
  - `/welcome_message` - Welcome new members
  - `/onboarding_checklist` - Onboarding tasks
  - `/company_intro` - Company information
  - `/team_introduction` - Team introductions

#### 11. **Treats** (`treats.py`)
- **Purpose**: Social interactions and treats
- **Commands**:
  - `/send_treat` - Send virtual treats
  - `/treat_history` - Treat transaction history
  - `/available_treats` - Browse available treats
  - `/treat_leaderboard` - Most generous users
  - `/custom_treat` - Create custom treats

#### 12. **Bug Reporting** (`bug_reporting.py`)
- **Purpose**: Bug tracking integration
- **Commands**:
  - `/report_bug` - Submit bug reports
  - `/view_bugs` - List bugs
  - `/assign_bug` - Assign bugs to developers
  - `/update_bug_status` - Update bug status
  - `/bug_statistics` - Bug metrics

#### 13. **Help System** (`help_system.py`)
- **Purpose**: Bot help and documentation
- **Commands**:
  - `/help` - Command help
  - `/bot_info` - Bot information
  - `/command_list` - Available commands
  - `/feature_guide` - Feature tutorials
  - `/support` - Support information

#### 14. **Error Handler** (`error_handler.py`)
- **Purpose**: Error handling and logging
- **Features**:
  - Global error catching
  - Error logging to database
  - User-friendly error messages
  - Error reporting to admins

---

## Web Application Features

### Core Modules (80+ routes)

#### 1. **Dashboard** (`/dashboard`)
- Real-time statistics and metrics
- Personalized user dashboard
- Quick action buttons
- Recent activity feed
- Attendance status widget
- Task progress indicators

#### 2. **Employee Management** (`/employees`)
- **Employee List** (`/employees`) - Paginated employee directory
- **Add Employee** (`/employees/add`) - New employee registration
- **Edit Employee** (`/employees/<id>/edit`) - Profile editing
- **View Employee** (`/employees/<id>/view`) - Detailed profile view
- **Delete Employee** (`/employees/<id>/delete`) - Employee removal
- **Bulk Upload** (`/employees/bulk-upload`) - CSV import
- **Export Data** (`/employees/export`) - CSV export
- **Status Toggle** (`/api/employees/<id>/toggle_status`) - Activate/deactivate
- **Role Change** (`/api/employees/<id>/change_role`) - Role management

#### 3. **Task Management** (`/tasks`)
- **Task List** (`/tasks`) - All tasks with filters
- **Add Task** (`/tasks/add`) - Create new tasks
- **Task API** (`/api/tasks`) - AJAX task operations
- **Assign Task** (`/api/tasks/<id>/assign`) - Task assignment
- **Update Status** (`/api/tasks/<id>/status`) - Progress updates
- **Delete Task** (`/api/tasks/<id>`) - Task removal

#### 4. **Project Management** (`/projects`)
- **Project List** (`/projects`) - All projects overview
- **Add Project** (`/projects/add`) - Create new projects
- **View Project** (`/projects/<id>/view`) - Project details
- **Project API** (`/api/projects`) - AJAX operations
- **Update Status** (`/api/projects/<id>/status`) - Status updates
- **Member Management** (`/api/projects/<id>/members`) - Team management
- **Progress Tracking** (`/api/projects/<id>/progress`) - Progress updates

#### 5. **Leave Management** (`/leaves`)
- **Leave List** (`/leaves`) - All leave requests
- **Request Leave** (`/leaves/request`) - Submit leave requests
- **Leave API Operations**:
  - `/api/leaves/<id>/approve` - Approve requests
  - `/api/leaves/<id>/reject` - Reject requests
  - `/api/leaves/<id>/cancel` - Cancel requests
  - `/api/leaves/<id>/view` - View details
  - `/api/leaves/<id>/delete` - Delete requests

#### 6. **Attendance System** (`/attendance`)
- **Attendance Dashboard** (`/attendance`) - Daily attendance view
- **Check-in/out API**:
  - `/api/attendance/checkin` - Clock in
  - `/api/attendance/checkout` - Clock out
  - `/api/attendance/status` - Current status
  - `/api/attendance/manual` - Manual entry (HR)

#### 7. **Payroll Management** (`/payroll`)
- **Payroll Dashboard** (`/payroll`) - Payroll overview
- **Employee Details** (`/api/employee-payroll-details/<id>`) - Salary info
- **Save Payroll** (`/api/save-payroll`) - Process payroll
- **Update Status** (`/api/payroll/<id>/status`) - Payment status

#### 8. **Salary Slip System**
- **Salary Slip Generator** (`/salary-slip-generator`) - Generate payslips
- **View Slip** (`/salary-slip/view/<id>`) - View generated slips
- **Download PDF** (`/salary-slip/pdf/<id>`) - PDF download
- **Company Template** (`/api/company-template`) - Template management
- **Employee Salary Details** APIs for salary management

#### 9. **Rewards System** (`/rewards`)
- **Rewards List** (`/rewards`) - Available rewards
- **Add Reward** (`/rewards/add`) - Create rewards
- **Edit Reward** (`/rewards/<id>/edit`) - Modify rewards
- **Rewards Analytics** (`/rewards/analytics`) - Usage statistics
- **Rewards Settings** (`/rewards/settings`) - System configuration
- **Reward Operations**:
  - `/api/rewards/<id>/toggle` - Enable/disable
  - `/api/rewards/<id>/redeem` - Redeem reward
  - `/api/rewards/<id>` - Delete reward

#### 10. **Social Activities** (`/social-activities`)
- **Activity Management** (`/social-activities`) - Manage activities
- **Activity Operations**:
  - `/api/social-activities/<id>/update` - Update activity
  - `/api/social-activities/<id>/toggle` - Enable/disable
  - `/api/user/<id>/social-stats` - User statistics
  - `/api/social-activities/leaderboard` - Activity leaderboard

#### 11. **Notifications** (`/notifications`)
- **Notification Center** (`/notifications`) - All notifications
- **Notification API**:
  - `/api/notifications` - Get notifications
  - `/api/notifications/<id>/read` - Mark as read
  - `/api/notifications/<id>/dismiss` - Dismiss notification
  - `/api/notifications/mark-all-read` - Mark all read
  - `/api/notifications/unread-count` - Unread count

#### 12. **Department Management** (`/departments`)
- **Department List** (`/departments`) - All departments
- **Department Operations**:
  - `/api/departments` - Add department
  - `/api/departments/<id>` - Edit department
  - `/api/departments/<id>/toggle` - Enable/disable
  - `/api/departments/<id>/employees` - Department employees

#### 13. **Recruitment System** (`/recruitment`)
- **Recruitment Dashboard** (`/recruitment`) - Hiring overview
- **Job Opening Management**:
  - `/recruitment/opening/add` - Add job opening
  - `/recruitment/opening/<id>/close` - Close opening
  - `/recruitment/opening/<id>/delete` - Delete opening
- **Application Management**:
  - `/recruitment/application/add` - Add application
  - `/recruitment/application/<id>/view` - View application
  - `/recruitment/application/<id>/update` - Update status
  - `/recruitment/application/<id>/delete` - Delete application
- **Interview Management**:
  - `/recruitment/interview/schedule` - Schedule interviews
  - `/recruitment/application/<id>/add-feedback` - Add feedback

#### 14. **Bug Reporting** (`/bugs`)
- **Bug List** (`/bugs`) - All reported bugs
- **Report Bug** (`/bugs/report`) - Submit bug reports
- **View Bug** (`/bugs/<id>`) - Bug details
- **Bug Operations**:
  - `/api/bugs/<id>/status` - Update status
  - `/api/bugs/<id>/assign` - Assign bug
  - `/api/bugs/<id>/comment` - Add comments

#### 15. **Audit & Logging** (`/audit-logs`)
- **Audit Dashboard** (`/audit-logs`) - System logs
- **Log Details** (`/audit/log-details/<id>`) - Detailed logs
- **Export Logs** (`/audit/export`) - Export audit data
- **Cleanup Logs** (`/audit/cleanup`) - Log maintenance
- **Audit Statistics** (`/audit/stats`) - Usage statistics

#### 16. **Holiday Management** (`/holidays`)
- **Holiday Calendar** (`/holidays`) - Company holidays
- **Add Holiday** (`/holidays/add`) - Add new holidays
- **Delete Holiday** (`/holidays/delete/<id>`) - Remove holidays

#### 17. **Visitor Management** (`/visitors`)
- **Visitor List** (`/visitors`) - All visitors
- **Add Visitor** (`/visitors/add`) - Register visitors
- **Visitor Operations**:
  - `/api/visitors/<id>/arrival` - Mark arrival
  - `/api/visitors/<id>/departure` - Mark departure
  - `/api/visitors/current-count` - Current visitor count

#### 18. **Meeting Management** (`/meetings`)
- **Meeting List** (`/meetings`) - All meetings
- **Add Meeting** (`/meetings/add`) - Schedule meetings
- **Meeting Operations**:
  - `/api/meetings/<id>/start` - Start meeting
  - `/api/meetings/<id>/end` - End meeting
  - `/api/meetings/upcoming-count` - Upcoming meetings

---

## API Endpoints

### Authentication APIs
- `GET /auth/discord/callback` - Discord OAuth callback
- `POST /auth/fallback` - Fallback login
- `GET /logout` - User logout

### Employee Management APIs
- `POST /api/check-employee-id` - Validate employee ID
- `POST /api/employees/<id>/toggle_status` - Toggle employee status
- `POST /api/employees/<id>/change_role` - Change employee role
- `GET /employees/download-template` - Download CSV template
- `GET /employees/export` - Export all employees
- `GET /employees/<id>/export` - Export individual employee

### Task Management APIs
- `GET /api/tasks` - Get tasks with filters
- `POST /api/tasks/<id>/assign` - Assign task
- `POST /api/tasks/<id>/status` - Update task status
- `DELETE /api/tasks/<id>` - Delete task

### Project Management APIs
- `GET /api/projects` - Get projects
- `POST /api/projects/<id>/status` - Update project status
- `GET /api/projects/<id>/members` - Get project members
- `POST /api/projects/<id>/members` - Add project member
- `DELETE /api/projects/<id>/members/<member_id>` - Remove member
- `POST /api/projects/<id>/progress` - Update progress
- `GET /api/projects/<id>/available-users` - Get available users

### Leave Management APIs
- `POST /api/leaves/<id>/approve` - Approve leave
- `POST /api/leaves/<id>/reject` - Reject leave
- `DELETE /api/leaves/<id>` - Delete leave
- `GET /api/leaves/<id>/view` - View leave details
- `POST /api/leaves/<id>/cancel` - Cancel leave

### Attendance APIs
- `POST /api/attendance/checkin` - Check in
- `POST /api/attendance/checkout` - Check out
- `POST /api/attendance/manual` - Manual attendance entry
- `GET /api/attendance/status` - Get attendance status

### Payroll APIs
- `GET /api/employee-payroll-details/<id>` - Get payroll details
- `POST /api/save-payroll` - Save payroll data
- `POST /api/payroll/<id>/status` - Update payroll status

### Salary Slip APIs
- `GET /api/employee-salary-details/<id>` - Get salary details
- `GET /api/company-template` - Get company template
- `POST /api/save-company-template` - Save template
- `POST /api/save-employee-salary-details` - Save salary details
- `POST /api/generate-salary-slip` - Generate salary slip
- `POST /api/preview-salary-slip` - Preview salary slip

### Rewards APIs
- `POST /api/rewards/<id>/toggle` - Toggle reward status
- `DELETE /api/rewards/<id>` - Delete reward
- `POST /api/rewards/<id>/redeem` - Redeem reward

### Social Activities APIs
- `POST /api/social-activities/<id>/update` - Update activity
- `POST /api/social-activities/<id>/toggle` - Toggle activity
- `GET /api/user/<id>/social-stats` - Get user social stats
- `GET /api/social-activities/leaderboard` - Get leaderboard

### Notification APIs
- `GET /api/notifications` - Get notifications
- `POST /api/notifications/<id>/read` - Mark as read
- `POST /api/notifications/<id>/dismiss` - Dismiss notification
- `POST /api/notifications/mark-all-read` - Mark all as read
- `GET /api/notifications/unread-count` - Get unread count

### Department APIs
- `POST /api/departments` - Add department
- `PUT /api/departments/<id>` - Edit department
- `POST /api/departments/<id>/toggle` - Toggle department
- `GET /api/departments/<id>/employees` - Get department employees

### Bug Reporting APIs
- `POST /api/bugs/<id>/status` - Update bug status
- `POST /api/bugs/<id>/assign` - Assign bug
- `POST /api/bugs/<id>/comment` - Add bug comment

### Visitor Management APIs
- `POST /api/visitors/<id>/arrival` - Mark visitor arrival
- `POST /api/visitors/<id>/departure` - Mark visitor departure
- `GET /api/visitors/current-count` - Get current visitor count

### Meeting Management APIs
- `POST /api/meetings/<id>/start` - Start meeting
- `POST /api/meetings/<id>/end` - End meeting
- `GET /api/meetings/upcoming-count` - Get upcoming meeting count

---

## Configuration & Setup

### Environment Variables
```env
# Discord Configuration
DISCORD_TOKEN=your_bot_token
APPLICATION_ID=your_application_id
DISCORD_CLIENT_ID=your_client_id
DISCORD_CLIENT_SECRET=your_client_secret

# Database Configuration
DATABASE_URL=postgresql://user:pass@host:port/dbname

# Discord Role IDs
ADMIN_ROLE_ID=role_id
HR_ROLE_ID=role_id
MANAGER_ROLE_ID=role_id
EMPLOYEE_ROLE_ID=role_id
DEVELOPER_ROLE_ID=role_id
DESIGNER_ROLE_ID=role_id
TESTER_ROLE_ID=role_id
CONTENT_WRITER_ROLE_ID=role_id

# Web App Configuration
SECRET_KEY=your_secret_key
FLASK_ENV=production
```

### Configuration Files

#### `config/bot_config.json`
```json
{
  "disabled_cogs": [],
  "disabled_commands": []
}
```

#### `config/route_permissions.json`
- **489 lines** of detailed permission configuration
- Route-based access control
- Permission groups for easier management
- Hierarchical role system integration

#### `rewards_settings.json`
```json
{
  "task_completion_points": 20,
  "project_completion_bonus": 50,
  "high_priority_multiplier": 2.0,
  "deadline_bonus": 5,
  "enable_levels": true,
  "points_per_level": 100,
  "max_level": 20
}
```

---

## Deployment Guide

### Prerequisites
1. **Python 3.8+** installed
2. **PostgreSQL** database setup
3. **Discord Bot** created with proper permissions
4. **Discord Application** for OAuth2

### Installation Steps

1. **Clone Repository**
```bash
git clone <repository-url>
cd DiscordBot
```

2. **Install Dependencies**
```bash
pip install -r requirements.txt
```

3. **Environment Setup**
```bash
cp .env.example .env
# Edit .env with your configurations
```

4. **Database Setup**
```bash
python -c "from models.database import create_tables; create_tables()"
```

5. **Create Admin User**
```bash
python setup_admin.py
```

6. **Start Services**
```bash
# Start both bot and web app
python start_services.py

# Or start individually
python bot.py &
python web_app.py
```

### Production Deployment

#### Using Docker (Recommended)
```dockerfile
FROM python:3.9-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
CMD ["python", "start_services.py"]
```

#### Using Heroku
```bash
# Heroku deployment
heroku create your-app-name
heroku addons:create heroku-postgresql:hobby-dev
heroku config:set DISCORD_TOKEN=your_token
git push heroku main
```

#### Using VPS/Server
```bash
# Use systemd service
sudo cp discord-bot.service /etc/systemd/system/
sudo systemctl enable discord-bot
sudo systemctl start discord-bot
```

---

## Feature List Summary

### 🤖 Discord Bot Features (150+ Commands)
1. **Task Management** - Create, assign, track, and manage tasks
2. **Employee Management** - Profile creation, updates, directory
3. **Leave Management** - Request, approve, track leave balances
4. **Attendance Tracking** - Check-in/out, reports, overtime
5. **Gamification** - Points, levels, rewards, leaderboards
6. **Project Management** - Create projects, assign teams, track progress
7. **Payroll Integration** - Salary info, payslip generation
8. **Celebrations** - Birthdays, anniversaries, achievements
9. **Social Activities** - Virtual treats, team interactions
10. **Bug Reporting** - Report and track bugs
11. **Admin Controls** - Bot management, user statistics
12. **Help System** - Comprehensive help and guides
13. **Welcome System** - New member onboarding
14. **Error Handling** - Graceful error management

### 🌐 Web Application Features (80+ Routes)
1. **Dashboard** - Personalized overview and metrics
2. **Employee Management** - Comprehensive HR management
3. **Task Management** - Web-based task interface
4. **Project Management** - Project creation and tracking
5. **Leave Management** - Leave requests and approvals
6. **Attendance System** - Digital attendance tracking
7. **Payroll Management** - Complete payroll processing
8. **Salary Slip Generation** - PDF payslip creation
9. **Rewards System** - Gamification management
10. **Social Activities** - Team engagement tools
11. **Notification System** - Real-time notifications
12. **Department Management** - Dynamic departments
13. **Recruitment System** - Complete hiring workflow
14. **Bug Tracking** - Integrated bug management
15. **Audit Logging** - System activity tracking
16. **Holiday Management** - Company holiday calendar
17. **Visitor Management** - Visitor tracking system
18. **Meeting Management** - Meeting scheduling and tracking
19. **Bulk Operations** - CSV import/export
20. **Advanced Analytics** - Reports and insights

### 🔧 Technical Features
1. **Hybrid Architecture** - Discord bot + Web application
2. **Role-based Security** - Multi-tier permissions
3. **Real-time Sync** - Discord ↔ Web integration
4. **Database Optimization** - Indexed queries, connection pooling
5. **Responsive Design** - Mobile-friendly interface
6. **API Architecture** - RESTful API endpoints
7. **Template System** - Modular UI components
8. **Configuration Management** - JSON-based settings
9. **Error Handling** - Comprehensive error management
10. **Logging System** - Detailed activity logs
11. **Background Tasks** - Automated processes
12. **Data Validation** - Input sanitization and validation
13. **Export/Import** - CSV data operations
14. **PDF Generation** - Document creation
15. **Timezone Support** - IST timezone handling

### 🎯 Business Features
1. **Complete HR Management** - End-to-end employee lifecycle
2. **Project Tracking** - Agile project management
3. **Time Management** - Attendance and leave tracking
4. **Payroll Processing** - Automated salary management
5. **Performance Tracking** - Task completion metrics
6. **Team Collaboration** - Social features and communication
7. **Compliance Management** - Audit trails and reporting
8. **Scalable Architecture** - Multi-department support
9. **Integration Ready** - API-first design
10. **Mobile Accessible** - Cross-device compatibility

---

## Conclusion

The Discord Bot HR Portal is a comprehensive, production-ready HR management system that combines the convenience of Discord integration with the power of a full-featured web application. With over 230 features across both platforms, it provides everything needed to manage a modern software company's HR operations.

The system is designed with scalability, security, and developer experience in mind, making it suitable for companies of all sizes. Its modular architecture allows for easy customization and extension, while the robust permission system ensures data security and role-appropriate access.

**Total Lines of Code**: ~25,000+ lines
**Total Features**: 230+ features
**Database Tables**: 25+ tables
**API Endpoints**: 80+ endpoints
**Discord Commands**: 150+ commands
**Web Routes**: 80+ routes

This documentation provides a complete overview of the system architecture, features, and implementation details for developers, administrators, and stakeholders.
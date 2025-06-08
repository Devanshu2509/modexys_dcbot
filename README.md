# Modexys Discord Bot

A comprehensive Discord bot for Modexys with features including task management, project tracking, leave management, attendance tracking, gamification, and more.

## Setup Instructions

1. Clone the repository:

```bash
git clone <repository-url>
cd DiscordBot
```

2. Create a virtual environment and install dependencies:

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

3. Set up your `.env` file with the following variables:

```env
# Discord Bot Token
DISCORD_TOKEN=your_discord_token_here

# Database Configuration
DATABASE_URL=postgresql://dev@localhost:5432/discord_bot

# Role IDs (Get these from your Discord server)
ADMIN_ROLE_ID=your_admin_role_id
MANAGER_ROLE_ID=your_manager_role_id
HR_ROLE_ID=your_hr_role_id
EMPLOYEE_ROLE_ID=your_employee_role_id
```

4. Run the database seeder to create initial data:

```bash
python database_seeder.py
```

5. Start the bot:

```bash
python bot.py
```

## Available Commands

All commands now use slash commands (`/`) for better Discord integration and user experience.

### Attendance System

- `/checkin`

  - Records your check-in time with beautiful confirmation
  - Example: `/checkin`

- `/checkout`

  - Records your check-out time and calculates work duration
  - Example: `/checkout`

- `/report [@user] [period]`
  - Generates detailed attendance reports with visual charts
  - Periods: daily, weekly, monthly
  - Example: `/report @username weekly`

### Leave Management

- `/request_leave <start_date> <end_date> <reason>`

  - Submit a leave request with automatic HR notification
  - Example: `/request_leave 2024-06-15 2024-06-20 Summer vacation`

- `/my_leaves`

  - View all your leave requests with status indicators
  - Example: `/my_leaves`

- `/pending_leaves` (HR only)

  - View all pending leave requests requiring approval
  - Example: `/pending_leaves`

- `/approve_leave <request_id>`

  - Approve a leave request (HR only)
  - Example: `/approve_leave 1`

- `/reject_leave <request_id> [reason]`
  - Reject a leave request with optional reason (HR only)
  - Example: `/reject_leave 1 Insufficient coverage`

### Gamification System

- `/points`

  - Check your points and level with beautiful visual displays
  - Example: `/points`

- `/leaderboard`

  - Show points leaderboard with rankings and badges
  - Example: `/leaderboard`

- `/add_points @user <points> <reason>`

  - Add points to a user (Admin only)
  - Example: `/add_points @username 100 Great performance`

- `/create_reward <name> <description> <points_required>`

  - Create a new reward (Admin only)
  - Example: `/create_reward Extra Day Off Get an extra day off work 1000`

- `/delete_reward <reward_id>`

  - Delete a reward from the system (Admin only)
  - Example: `/delete_reward 1`

- `/rewards`

  - View all available rewards in the reward shop
  - Example: `/rewards`

- `/redeem <reward_id>`
  - Redeem a reward with your points
  - Example: `/redeem 1`

### Payroll System

- `/salary_details`

  - View your salary details (DM only for security)
  - Example: `/salary_details`

- `/update_salary @user <new_salary>`

  - Update an employee's salary (HR only)
  - Example: `/update_salary @username 55000`

- `/payslip <month>`

  - Generate your payslip (DM only for security)
  - Format: MM-YYYY
  - Example: `/payslip 04-2024`

- `/bulk_salary_update`
  - Get Excel template for bulk salary updates (HR only)
  - Example: `/bulk_salary_update`

### Celebrations

- `/set_birthday <date>`

  - Set your birthday for automatic celebrations
  - Format: DD-MM
  - Example: `/set_birthday 25-12`

- `/upcoming_celebrations`
  - View upcoming birthdays and work anniversaries
  - Example: `/upcoming_celebrations`

### Employee Management (HR Only)

- `/create_employee @user <name> <email> <role> <department> <join_date> [salary]`

  - Create a new employee profile and link it to Discord user
  - Example: `/create_employee @john John Doe john.doe@company.com Developer Engineering 2024-01-15 75000`

- `/update_employee @user <field> <value>`

  - Update specific employee profile fields
  - Fields: name, email, role, department, salary
  - Example: `/update_employee @john role Senior Developer`

- `/delete_employee @user`

  - Delete an employee profile from the system
  - Example: `/delete_employee @john`

- `/employee_profile @user`
  - View complete employee profile information
  - Example: `/employee_profile @john`

### Project Management

- `/create_project <name> <description> <start_date> <end_date>`

  - Creates a new project (Manager/Admin only)
  - Example: `/create_project HR Portal Employee self-service portal 2024-06-01 2024-07-01`

- `/update_project <project_id> <status>`

  - Updates project status (Manager/Admin only)
  - Valid statuses: active, on_hold, completed, cancelled
  - Example: `/update_project 1 completed`

- `/list_projects [status]`
  - Lists all projects, optionally filtered by status
  - Example: `/list_projects active`

### Task Management

- `/create_task <assignee> <title> <description> <deadline> [priority]`

  - Create a new task and assign to a user (Manager/Admin only)
  - Example: `/create_task @john Complete Project Report Write Q4 report 2024-03-20 15:00 high`

- `/update_task <task_id> <status>`

  - Update a task's status (task assignee, creator, or Manager/Admin)
  - Valid statuses: pending, in_progress, completed, cancelled
  - Example: `/update_task 1 completed`

- `/my_tasks [status]`
  - View your assigned tasks with optional status filter
  - Example: `/my_tasks pending`

## Role Permissions

### Admin Role

- Full access to all commands
- Can manage all tasks, projects, and users
- Can view all reports and statistics

### Manager Role

- Can create and assign tasks
- Can approve/reject leave requests
- Can view team reports
- Can manage projects

### HR Role

- Can manage attendance records
- Can handle leave requests
- Can manage celebrations
- Can generate HR reports
- Can update employee salaries

### Employee Role

- Can view and update assigned tasks
- Can request leaves
- Can manage own attendance
- Can participate in gamification

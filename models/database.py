from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, Date
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime
import os
from dotenv import load_dotenv
from utils.timezone import get_ist_now, convert_to_ist
import pytz

load_dotenv()

Base = declarative_base()

# Database connection
def get_db_session():
    database_url = os.getenv('DATABASE_URL')
    
    if not database_url:
       
        db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'hrbot.db')
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        database_url = f'sqlite:///{db_path}'
    else:
        
        if database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql://', 1)
    
   
    engine = create_engine(
        database_url,
        pool_size=5,  # Maximum number of connections in the pool
        max_overflow=10,  # Maximum number of connections that can be created beyond pool_size
        pool_timeout=30,  # Timeout for getting a connection from the pool
        pool_recycle=1800,  # Recycle connections after 30 minutes
        echo=False  # Set to True to see SQL queries in logs
    )
    
   
    Base.metadata.create_all(engine)
 
    Session = sessionmaker(bind=engine)
    return Session()

# Task Management Models
class Task(Base):
    __tablename__ = 'tasks'
    
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    created_at = Column(DateTime, default=get_ist_now)
    deadline = Column(DateTime)
    status = Column(String(50), default='pending')
    assigned_to = Column(String(100))  # Discord User ID
    created_by = Column(String(100))   # Discord User ID
    points = Column(Integer, default=0)  # For gamification
    priority = Column(String(50), default='medium')  # Task priority (low, medium, high)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # NEW: Project relationship - Tasks must belong to a project
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    
    # Relationships
    project = relationship("Project", back_populates="tasks")

    def get_assigned_to_name(self, session):
        """Get display name for assigned user"""
        return get_user_display_name(session, self.assigned_to)
    
    def get_created_by_name(self, session):
        """Get display name for creator"""
        return get_user_display_name(session, self.created_by)

# Project Models
class Project(Base):
    __tablename__ = 'projects'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(String(50), default='planning')  # planning, active, on_hold, completed, cancelled
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # NEW: Enhanced project management fields
    created_by = Column(String(100))  # Discord User ID of project creator
    project_manager = Column(String(100))  # Discord User ID of project manager
    priority = Column(String(50), default='medium')  # Project priority
    budget = Column(Float, nullable=True)  # Project budget
    progress_percentage = Column(Integer, default=0)  # Project completion percentage
    
    # Relationships
    tasks = relationship("Task", back_populates="project", cascade="all, delete-orphan")
    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")
    
    def get_created_by_name(self, session):
        """Get display name for project creator"""
        return get_user_display_name(session, self.created_by)
    
    def get_project_manager_name(self, session):
        """Get display name for project manager"""
        return get_user_display_name(session, self.project_manager)
    
    def calculate_progress(self, session):
        """Calculate project progress based on completed tasks"""
        if not self.tasks:
            return 0
        
        completed_tasks = len([task for task in self.tasks if task.status == 'completed'])
        total_tasks = len(self.tasks)
        
        if total_tasks == 0:
            return 0
        
        progress = int((completed_tasks / total_tasks) * 100)
        
        # Update the progress percentage in database
        self.progress_percentage = progress
        session.commit()
        
        return progress
    
    def get_task_statistics(self):
        """Get task statistics for this project"""
        if not self.tasks:
            return {
                'total': 0,
                'pending': 0,
                'in_progress': 0,
                'completed': 0,
                'overdue': 0
            }
        
        from datetime import datetime
        current_time = datetime.utcnow()
        
        stats = {
            'total': len(self.tasks),
            'pending': 0,
            'in_progress': 0,
            'completed': 0,
            'overdue': 0
        }
        
        for task in self.tasks:
            if task.status == 'completed':
                stats['completed'] += 1
            elif task.status == 'in_progress':
                stats['in_progress'] += 1
            elif task.status == 'pending':
                stats['pending'] += 1
            
            # Check for overdue tasks
            if task.status != 'completed' and task.deadline and task.deadline < current_time:
                stats['overdue'] += 1
        
        return stats

# NEW: Project Member Management
class ProjectMember(Base):
    __tablename__ = 'project_members'
    
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    role = Column(String(50), default='member')  # member, lead, manager
    joined_at = Column(DateTime, default=get_ist_now)
    
    # Relationships
    project = relationship("Project", back_populates="members")
    
    def get_user_name(self, session):
        """Get display name for project member"""
        return get_user_display_name(session, self.user_id)

# Leave Management Models
class LeaveRequest(Base):
    __tablename__ = 'leave_requests'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100))  # Discord User ID
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    reason = Column(Text)
    status = Column(String(50), default='pending')
    approved_by = Column(String(100))  # Discord User ID
    rejection_reason = Column(Text)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    def get_user_name(self, session):
        """Get display name for user"""
        return get_user_display_name(session, self.user_id)
    
    def get_approved_by_name(self, session):
        """Get display name for approver"""
        return get_user_display_name(session, self.approved_by)

# Attendance Models
class Attendance(Base):
    __tablename__ = 'attendance'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String, nullable=False)
    date = Column(Date, nullable=False)
    check_in = Column(DateTime(timezone=True))
    check_out = Column(DateTime(timezone=True))
    total_hours = Column(Float)
    created_at = Column(DateTime(timezone=True), default=lambda: get_ist_now())
    updated_at = Column(DateTime(timezone=True), default=lambda: get_ist_now(), onupdate=lambda: get_ist_now())

    def __init__(self, user_id: str, date: datetime.date, check_in: datetime = None, check_out: datetime = None):
        self.user_id = user_id
        self.date = date
        self.check_in = check_in
        self.check_out = check_out

# Gamification Models
class UserPoints(Base):
    __tablename__ = 'user_points'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100))  # Discord User ID
    points = Column(Integer, default=0)
    level = Column(Integer, default=1)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

class Reward(Base):
    __tablename__ = 'rewards'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(200))
    description = Column(Text)
    points_required = Column(Integer)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

# Interaction Logging Model
class InteractionLog(Base):
    __tablename__ = 'interaction_logs'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100))  # Discord User ID
    user_name = Column(String(200))  # Discord Username
    interaction_type = Column(String(100))  # Type of interaction (command, message, reaction, etc.)
    command_name = Column(String(200), nullable=True)  # Name of the command if applicable
    content = Column(Text, nullable=True)  # Content of the interaction
    channel_id = Column(String(100))  # Discord Channel ID
    channel_name = Column(String(200))  # Discord Channel Name
    guild_id = Column(String(100))  # Discord Server ID
    guild_name = Column(String(200))  # Discord Server Name
    status = Column(String(50))  # Success, Failed, etc.
    error_message = Column(Text, nullable=True) 
    timestamp = Column(DateTime, default=get_ist_now)

# Unified User model synchronized with Discord Bot and Web App
class User(Base):
    __tablename__ = 'users'
    
    # Core identification fields
    id = Column(Integer, primary_key=True)
    discord_id = Column(String(100), unique=True, nullable=False)
    discord_username = Column(String(200), nullable=True)
    
    # Authentication fields
    email = Column(String(200), unique=True, nullable=True)
    password_hash = Column(String(200), nullable=True)
    
    # Name fields (combining bot and web app needs)
    name = Column(String(200), nullable=False)  # Primary display name (used by web app)
    real_name = Column(String(200), nullable=True)  # Full legal name (used by bot commands)
    
    # Role and permissions
    role = Column(String(50), nullable=False, default='employee')  # System role (admin, hr, manager, employee)
    
    # Work information (now available for bot)
    department = Column(String(100), nullable=True)  # Employee department
    join_date = Column(Date, nullable=True)  # Employment start date
    salary = Column(Float, nullable=True)  # Annual salary
    
    # Personal information (for celebrations)
    birth_date = Column(Date, nullable=True)  # Birthday for celebrations
    
    # Discord profile information
    avatar_url = Column(String(500), nullable=True)  # Discord avatar URL
    
    # System fields
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # Flask-Login integration
    def is_authenticated(self):
        return True
    
    def is_active_user(self):
        return self.is_active
    
    def is_anonymous(self):
        return False
    
    def get_id(self):
        return str(self.id)
    
    @property
    def display_name(self):
        """Return the best available name for display - prioritizes real_name for bot, name for web"""
        return self.real_name or self.name or self.discord_username
    
    @property
    def web_display_name(self):
        """Return name for web app display"""
        return self.name or self.real_name or self.discord_username
    
    @property
    def bot_display_name(self):
        """Return name for bot display"""
        return self.real_name or self.name or self.discord_username

# Payroll Models
class Payroll(Base):
    __tablename__ = 'payroll'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), ForeignKey('users.discord_id'))  # Employee
    month = Column(Integer, nullable=False)
    year = Column(Integer, nullable=False)
    
    # JSON Storage for flexible payroll data (same as salary slips)
    payroll_data = Column(Text, nullable=True)  # JSON string for all payroll info
    
    # Quick access fields (calculated from JSON)
    net_salary = Column(Float, nullable=False)
    
    # Legacy fields for backward compatibility
    basic_salary = Column(Float, nullable=True)
    allowances = Column(Float, default=0.0)
    deductions = Column(Float, default=0.0)
    
    # Status tracking
    status = Column(String(50), default='pending')  # pending, processed, paid
    
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id], primaryjoin="Payroll.user_id == User.discord_id")
    
    def get_user_name(self, session):
        """Get display name for user"""
        return get_user_display_name(session, self.user_id)
    
    def get_payroll_data(self):
        """Get payroll data as dictionary"""
        import json
        if self.payroll_data:
            try:
                return json.loads(self.payroll_data)
            except:
                pass
        return {}
    
    def set_payroll_data(self, data_dict):
        """Set payroll data from dictionary"""
        import json
        self.payroll_data = json.dumps(data_dict)
    
    @property
    def pay_period(self):
        """Get pay period as datetime for template compatibility"""
        from datetime import datetime
        return datetime(self.year, self.month, 1)
    
    @property
    def employee(self):
        """Get employee for template compatibility"""
        return self.user
    
    @property
    def base_salary(self):
        """Alias for basic_salary for template compatibility"""
        return self.basic_salary or 0.0
    
    @property
    def total_amount(self):
        """Alias for net_salary for template compatibility"""
        return self.net_salary
    
    @property
    def gross_earnings(self):
        """Get gross earnings from payroll data"""
        data = self.get_payroll_data()
        return data.get('gross_earnings', 0.0)
    
    @property
    def total_deductions(self):
        """Get total deductions from payroll data"""
        data = self.get_payroll_data()
        return data.get('total_deductions', 0.0)
    
    @property
    def payment_date(self):
        """Get payment date from payroll data"""
        data = self.get_payroll_data()
        payment_date_str = data.get('payment_date')
        if payment_date_str:
            from datetime import datetime
            try:
                return datetime.strptime(payment_date_str, '%Y-%m-%d').date()
            except:
                pass
        return None
    
    def set_payment_date(self, date_obj):
        """Set payment date in payroll data"""
        data = self.get_payroll_data()
        if date_obj:
            data['payment_date'] = date_obj.strftime('%Y-%m-%d')
        else:
            data.pop('payment_date', None)
        self.set_payroll_data(data)

# Enhanced Salary Slip Models for detailed payroll management
class SalarySlipTemplate(Base):
    __tablename__ = 'salary_slip_templates'
    
    id = Column(Integer, primary_key=True)
    template_name = Column(String(100), nullable=False, default='Default Template')
    company_name = Column(String(200), nullable=False, default='Your Company Name')
    company_address = Column(Text, nullable=True)
    is_default = Column(Boolean, default=True)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

class EmployeeSalaryDetails(Base):
    __tablename__ = 'employee_salary_details'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), ForeignKey('users.discord_id'), nullable=False)
    employee_id = Column(String(50), nullable=True)  # Company employee ID
    
    # Bank Details
    bank_name = Column(String(100), nullable=True)
    bank_account_number = Column(String(50), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    micr_code = Column(String(20), nullable=True)
    
    # Work Details
    designation = Column(String(100), nullable=True)
    department = Column(String(100), nullable=True)
    
    # JSON Storage for Salary Components - More flexible for future additions
    earnings_data = Column(Text, nullable=True)  # JSON string for all earnings
    deductions_data = Column(Text, nullable=True)  # JSON string for all deductions
    
    # Auto-calculated fields
    gross_earnings = Column(Float, default=0.0)
    total_deductions = Column(Float, default=0.0)
    net_salary = Column(Float, default=0.0)
    
    # Timestamps
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # Relationship to User
    user = relationship("User", foreign_keys=[user_id], primaryjoin="EmployeeSalaryDetails.user_id == User.discord_id")
    
    def get_earnings_data(self):
        """Get earnings data as dictionary"""
        import json
        if self.earnings_data:
            try:
                return json.loads(self.earnings_data)
            except:
                pass
        # Default earnings structure
        return {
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
    
    def get_deductions_data(self):
        """Get deductions data as dictionary"""
        import json
        if self.deductions_data:
            try:
                return json.loads(self.deductions_data)
            except:
                pass
        # Default deductions structure
        return {
            'provident_fund': 0.0,
            'esi': 0.0,
            'income_tax': 0.0,
            'tds': 0.0,
            'professional_tax': 0.0,
            'loan_deduction': 0.0,
            'other_deductions': 0.0
        }
    
    def set_earnings_data(self, earnings_dict):
        """Set earnings data from dictionary"""
        import json
        self.earnings_data = json.dumps(earnings_dict)
    
    def set_deductions_data(self, deductions_dict):
        """Set deductions data from dictionary"""
        import json
        self.deductions_data = json.dumps(deductions_dict)
    
    def calculate_totals(self):
        """Calculate gross earnings, total deductions, and net salary"""
        earnings = self.get_earnings_data()
        deductions = self.get_deductions_data()
        
        self.gross_earnings = sum(earnings.values())
        self.total_deductions = sum(deductions.values())
        self.net_salary = self.gross_earnings - self.total_deductions
        
    def get_earnings_breakdown(self):
        """Get earnings breakdown as a dictionary with formatted names"""
        earnings = self.get_earnings_data()
        return {
            'Basic Salary': earnings.get('basic_salary', 0.0),
            'House Rent Allowance': earnings.get('house_rent_allowance', 0.0),
            'Conveyance Allowance': earnings.get('conveyance_allowance', 0.0),
            'Medical Allowance': earnings.get('medical_allowance', 0.0),
            'Special Allowance': earnings.get('special_allowance', 0.0),
            'Other Allowances': earnings.get('other_allowances', 0.0),
            'Bonus': earnings.get('bonus', 0.0),
            'Arrear': earnings.get('arrear', 0.0),
            'Incentive': earnings.get('incentive', 0.0)
        }
    
    def get_deductions_breakdown(self):
        """Get deductions breakdown as a dictionary with formatted names"""
        deductions = self.get_deductions_data()
        return {
            'Provident Fund': deductions.get('provident_fund', 0.0),
            'ESI': deductions.get('esi', 0.0),
            'Income Tax': deductions.get('income_tax', 0.0),
            'TDS': deductions.get('tds', 0.0),
            'Professional Tax': deductions.get('professional_tax', 0.0),
            'Loan Deduction': deductions.get('loan_deduction', 0.0),
            'Other Deductions': deductions.get('other_deductions', 0.0)
        }

class SalarySlip(Base):
    __tablename__ = 'salary_slips'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), ForeignKey('users.discord_id'), nullable=False)
    employee_salary_details_id = Column(Integer, ForeignKey('employee_salary_details.id'), nullable=False)
    
    # Pay period details
    pay_period_month = Column(Integer, nullable=False)
    pay_period_year = Column(Integer, nullable=False)
    pay_date = Column(Date, nullable=False)
    
    # Attendance details
    paid_days = Column(Integer, default=30)
    lop_days = Column(Integer, default=0)
    
    # JSON Storage for all salary data (flexible and future-proof)
    earnings_snapshot = Column(Text, nullable=False, default='{}')  # JSON snapshot of earnings
    deductions_snapshot = Column(Text, nullable=False, default='{}')  # JSON snapshot of deductions
    
    # Calculated totals
    gross_earnings = Column(Float, nullable=False)
    total_deductions = Column(Float, nullable=False)
    net_salary = Column(Float, nullable=False)
    
    # Metadata
    generated_by = Column(String(100), nullable=False)  # HR user who generated this
    status = Column(String(50), default='generated')  # generated, sent, viewed
    
    # Timestamps
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id], primaryjoin="SalarySlip.user_id == User.discord_id")
    employee_details = relationship("EmployeeSalaryDetails", foreign_keys=[employee_salary_details_id])
    
    def get_pay_period_string(self):
        """Get formatted pay period string"""
        from datetime import datetime
        return datetime(self.pay_period_year, self.pay_period_month, 1).strftime('%B %Y')
    
    def get_amount_in_words(self):
        """Convert net salary amount to words"""
        return number_to_words(self.net_salary)
    
    def get_earnings_data(self):
        """Get earnings data from snapshot"""
        import json
        try:
            return json.loads(self.earnings_snapshot)
        except:
            return {}
    
    def get_deductions_data(self):
        """Get deductions data from snapshot"""
        import json
        try:
            return json.loads(self.deductions_snapshot)
        except:
            return {}
    
    def get_earnings_breakdown(self):
        """Get earnings breakdown with formatted names from JSON data"""
        earnings = self.get_earnings_data()
        return {
            'Basic Salary': earnings.get('basic_salary', 0.0),
            'House Rent Allowance': earnings.get('house_rent_allowance', 0.0),
            'Conveyance Allowance': earnings.get('conveyance_allowance', 0.0),
            'Medical Allowance': earnings.get('medical_allowance', 0.0),
            'Special Allowance': earnings.get('special_allowance', 0.0),
            'Other Allowances': earnings.get('other_allowances', 0.0),
            'Bonus': earnings.get('bonus', 0.0),
            'Arrear': earnings.get('arrear', 0.0),
            'Incentive': earnings.get('incentive', 0.0)
        }
    
    def get_deductions_breakdown(self):
        """Get deductions breakdown with formatted names from JSON data"""
        deductions = self.get_deductions_data()
        return {
            'Provident Fund': deductions.get('provident_fund', 0.0),
            'ESI': deductions.get('esi', 0.0),
            'Income Tax': deductions.get('income_tax', 0.0),
            'TDS': deductions.get('tds', 0.0),
            'Professional Tax': deductions.get('professional_tax', 0.0),
            'Loan Deduction': deductions.get('loan_deduction', 0.0),
            'Other Deductions': deductions.get('other_deductions', 0.0)
        }

# Helper functions for salary slip management
def get_or_create_employee_salary_details(session, user_id):
    """Get or create employee salary details record"""
    details = session.query(EmployeeSalaryDetails).filter_by(user_id=str(user_id)).first()
    if not details:
        details = EmployeeSalaryDetails(user_id=str(user_id))
        session.add(details)
        session.commit()
    return details

def number_to_words(amount):
    """Convert number to words for Indian currency"""
    try:
        # Simple implementation for Indian Rupees
        # For a full implementation, you might want to use a library like num2words
        amount = int(amount)
        if amount == 0:
            return "Zero Rupees Only"
        
        # Basic conversion (simplified)
        ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", 
                "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", 
                "Seventeen", "Eighteen", "Nineteen"]
        
        tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
        
        def convert_hundreds(n):
            result = ""
            if n >= 100:
                result += ones[n // 100] + " Hundred "
                n %= 100
            if n >= 20:
                result += tens[n // 10] + " "
                n %= 10
            if n > 0:
                result += ones[n] + " "
            return result
        
        if amount < 1000:
            return convert_hundreds(amount) + "Rupees Only"
        elif amount < 100000:
            thousands = amount // 1000
            remainder = amount % 1000
            result = convert_hundreds(thousands) + "Thousand "
            if remainder > 0:
                result += convert_hundreds(remainder)
            return result + "Rupees Only"
        else:
            # For larger amounts, simplified
            return f"Rupees {amount:,} Only"
            
    except:
        return f"Rupees {amount:,.2f} Only"

# Helper functions for name resolution
def get_user_display_name(session, discord_id):
    """Get display name for a Discord ID"""
    if not discord_id:
        return "Unknown User"
    
    user = session.query(User).filter_by(discord_id=str(discord_id)).first()
    if user:
        return user.display_name
    return f"User #{discord_id}"

def get_user_by_discord_id(session, discord_id):
    """Get user by Discord ID"""
    return session.query(User).filter_by(discord_id=str(discord_id)).first() 
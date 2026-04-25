from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, ForeignKey, Float, Text, Date, Index, func, or_, and_, CheckConstraint, UniqueConstraint, ForeignKeyConstraint
from sqlalchemy.sql import expression
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from datetime import datetime, timedelta, date ,timezone
import os
import logging
# from dotenv import load_dotenv
from utils.timezone import get_ist_now, convert_to_ist
import pytz

# load_dotenv()

Base = declarative_base()
logger = logging.getLogger(__name__)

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
    
   
    # Optimized database connection pool configuration
    engine = create_engine(
        database_url,
        pool_size=10,         
        max_overflow=20,      
        pool_timeout=30,     
        pool_recycle=3600,     
        pool_pre_ping=True,   
        echo=False,           
        
        connect_args={
            "check_same_thread": False,
            "timeout": 20,
            "isolation_level": None, 
        } if 'sqlite' in database_url else {}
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
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    deadline = Column(DateTime(timezone=True))
    status = Column(String(50), default='pending')
    assigned_to = Column(String(100))  # Discord User ID
    created_by = Column(String(100))   # Discord User ID
    points = Column(Integer, default=0)  # For gamification
    priority = Column(String(50), default='medium')  # Task priority (low, medium, high)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
 
    project_id = Column(Integer, ForeignKey('projects.id'), nullable=False)
    
    project = relationship("Project", back_populates="tasks")
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_task_assigned_to', 'assigned_to'),
        Index('idx_task_status', 'status'),
        Index('idx_task_project_id', 'project_id'),
        Index('idx_task_created_at', 'created_at'),
        Index('idx_task_deadline', 'deadline'),
        Index('idx_task_status_assigned', 'status', 'assigned_to'), 
    )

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
    status = Column(String(50), default='planning')  
    start_date = Column(DateTime(timezone=True))
    end_date = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    created_by = Column(String(100)) 
    project_manager = Column(String(100))
    priority = Column(String(50), default='medium')
    budget = Column(Float, nullable=True) 
    progress_percentage = Column(Integer, default=0)
    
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
        
        self.progress_percentage = progress
        session.commit()
        
        return progress
    
    @property
    def progress(self):
        return self.progress_percentage or 0
    
    @progress.setter
    def progress(self, value):
        """Set progress percentage"""
        self.progress_percentage = value
    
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
        IST = pytz.timezone("Asia/Kolkata")
        current_time = datetime.now(IST)
        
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
    joined_at = Column(DateTime(timezone=True), default=get_ist_now)
    
    # Relationships
    project = relationship("Project", back_populates="members")
    
    def get_user_name(self, session):
        """Get display name for project member"""
        return get_user_display_name(session, self.user_id)

# Department Management Model
class Department(Base):
    """Model for managing departments dynamically"""
    __tablename__ = 'departments'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)  
    description = Column(Text, nullable=True)  
    head_user_id = Column(String(100), nullable=True) 
    
    # Department settings
    is_active = Column(Boolean, default=True)  
    color = Column(String(7), default='#0066cc')
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_department_name', 'name'),
        Index('idx_department_active', 'is_active'),
    )
    
    def get_head_name(self, session):
        """Get display name for department head"""
        if self.head_user_id is not None and self.head_user_id != "":
            return get_user_display_name(session, self.head_user_id)
        return None
    
    def get_employee_count(self, session):
        """Get number of employees in this department"""
        return session.query(User).filter(
            User.department == self.name,
            User.is_active.is_(True)
        ).count()
    
    def get_employees(self, session):
        """Get all employees in this department"""
        return session.query(User).filter(
            User.department == self.name,
            User.is_active.is_(True)
        ).all()
    
    def __repr__(self):
        return f"<Department(name='{self.name}', active={self.is_active})>"

# Leave Management Models
class LeaveRequest(Base):
    __tablename__ = 'leave_requests'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100)) 
    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=False)
    reason = Column(Text)
    leave_type = Column(String(50), default='annual')  
    status = Column(String(50), default='pending')
    approved_by = Column(String(100)) 
    rejection_reason = Column(Text)
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    half_day = Column(Boolean, default=False) 
    half_day_type = Column(String(10)) 
    
    def get_user_name(self, session):
        """Get display name for user"""
        return get_user_display_name(session, self.user_id)
    
    def get_approved_by_name(self, session):
        """Get display name for approver"""
        return get_user_display_name(session, self.approved_by)
    
    def get_duration_days(self):
        """Calculate duration in days, accounting for half-day leaves"""
        if self.half_day is not None and self.half_day == True:
            return 0.5
        return (self.end_date - self.start_date).days + 1
    
    @property 
    def days(self):
        """Property to get duration in days for template access"""
        return self.get_duration_days()
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_leave_user_id', 'user_id'),
        Index('idx_leave_status', 'status'),
        Index('idx_leave_start_date', 'start_date'),
        Index('idx_leave_end_date', 'end_date'),
        Index('idx_leave_user_status', 'user_id', 'status'),  
    )

class UserLeaveBalance(Base):
    """Model to track user leave balances according to MODEXYS leave policy"""
    __tablename__ = 'user_leave_balances'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False) 
    year = Column(Integer, nullable=False)  
    
    # Earned Leave / Privilege Leave (EL/PL) - 10 days per year
    earned_leaves_allocated = Column(Float, default=10.0)
    earned_leaves_used = Column(Float, default=0.0)
    earned_leaves_pending = Column(Float, default=0.0)
    earned_leaves_carried_forward = Column(Float, default=0.0)  # Up to 7 days
    
    # Casual Leave (CL) - 7 days per year
    casual_leaves_allocated = Column(Float, default=7.0)
    casual_leaves_used = Column(Float, default=0.0)
    casual_leaves_pending = Column(Float, default=0.0)
    
    # Sick Leave (SL) - 7 days per year
    sick_leaves_allocated = Column(Float, default=7.0)
    sick_leaves_used = Column(Float, default=0.0)
    sick_leaves_pending = Column(Float, default=0.0)
    
    # Compensatory Off
    comp_off_available = Column(Float, default=0.0)
    comp_off_used = Column(Float, default=0.0)
    
    # Leave Without Pay
    lwp_days_used = Column(Integer, default=0)
    
    # Attendance tracking for EL/PL eligibility (80% requirement)
    monthly_attendance_percentage = Column(Float, default=0.0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Unique constraint to ensure one record per user per year
    __table_args__ = (
        Index('idx_user_year', 'user_id', 'year', unique=True),
    )
    
    @property
    def earned_leaves_remaining(self):
        """Calculate remaining earned leaves including carry forward"""
        total_available = self.earned_leaves_allocated + self.earned_leaves_carried_forward
        return total_available - self.earned_leaves_used - self.earned_leaves_pending
    
    @property
    def casual_leaves_remaining(self):
        """Calculate remaining casual leaves"""
        return self.casual_leaves_allocated - self.casual_leaves_used - self.casual_leaves_pending
    
    @property
    def sick_leaves_remaining(self):
        """Calculate remaining sick leaves"""
        return self.sick_leaves_allocated - self.sick_leaves_used - self.sick_leaves_pending
    
    @property
    def comp_off_remaining(self):
        """Calculate remaining compensatory off days"""
        return self.comp_off_available - self.comp_off_used
    
    @property
    def total_paid_leaves_remaining(self):
        """Calculate total remaining paid leaves"""
        return (self.earned_leaves_remaining + 
                self.casual_leaves_remaining + 
                self.sick_leaves_remaining + 
                self.comp_off_remaining)
    
    def can_apply_leave(self, leave_type, days_requested, user=None):
        """Check if user can apply for requested days based on leave type"""
        if leave_type == 'earned_leave':
            probation_completed = user.probation_completed if user else False
            return self.earned_leaves_remaining >= days_requested and probation_completed
        elif leave_type == 'casual_leave':
            return self.casual_leaves_remaining >= days_requested
        elif leave_type == 'sick_leave':
            return self.sick_leaves_remaining >= days_requested
        elif leave_type == 'comp_off':
            return self.comp_off_remaining >= days_requested
        elif leave_type == 'lwp':
            return True  # LWP is always available
        return False
    
    def add_pending_leave(self, leave_type, days):
        """Add pending leave days for specific leave type"""
        if leave_type == 'earned_leave':
            self.earned_leaves_pending += days
        elif leave_type == 'casual_leave':
            self.casual_leaves_pending += days
        elif leave_type == 'sick_leave':
            self.sick_leaves_pending += days
    
    def remove_pending_leave(self, leave_type, days):
        """Remove pending leave days for specific leave type"""
        if leave_type == 'earned_leave':
            self.earned_leaves_pending = max(0, self.earned_leaves_pending - days)
        elif leave_type == 'casual_leave':
            self.casual_leaves_pending = max(0, self.casual_leaves_pending - days)
        elif leave_type == 'sick_leave':
            self.sick_leaves_pending = max(0, self.sick_leaves_pending - days)
    
    def approve_leave(self, leave_type, days):
        """Move pending leave to used leave for specific leave type"""
        if leave_type == 'earned_leave':
            self.earned_leaves_pending = max(0, self.earned_leaves_pending - days)
            self.earned_leaves_used += days
        elif leave_type == 'casual_leave':
            self.casual_leaves_pending = max(0, self.casual_leaves_pending - days)
            self.casual_leaves_used += days
        elif leave_type == 'sick_leave':
            self.sick_leaves_pending = max(0, self.sick_leaves_pending - days)
            self.sick_leaves_used += days
        elif leave_type == 'comp_off':
            self.comp_off_used += days
        elif leave_type == 'lwp':
            self.lwp_days_used += days
    
    def reject_leave(self, leave_type, days):
        """Remove pending leave days when rejected"""
        self.remove_pending_leave(leave_type, days)
    
    def get_leave_summary(self):
        """Get a summary of all leave types status"""
        return {
            'earned_leave': {
                'allocated': self.earned_leaves_allocated,
                'carried_forward': self.earned_leaves_carried_forward,
                'used': self.earned_leaves_used,
                'pending': self.earned_leaves_pending,
                'remaining': self.earned_leaves_remaining
            },
            'casual_leave': {
                'allocated': self.casual_leaves_allocated,
                'used': self.casual_leaves_used,
                'pending': self.casual_leaves_pending,
                'remaining': self.casual_leaves_remaining
            },
            'sick_leave': {
                'allocated': self.sick_leaves_allocated,
                'used': self.sick_leaves_used,
                'pending': self.sick_leaves_pending,
                'remaining': self.sick_leaves_remaining
            },
            'comp_off': {
                'available': self.comp_off_available,
                'used': self.comp_off_used,
                'remaining': self.comp_off_remaining
            },
            'lwp': {
                'used': self.lwp_days_used
            },
            'total_paid_remaining': self.total_paid_leaves_remaining,
            'attendance_percentage': self.monthly_attendance_percentage
        }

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

    def __init__(self, user_id: str, date, check_in=None, check_out=None):
        self.user_id = user_id
        self.date = date
        self.check_in = check_in
        self.check_out = check_out

class ZKTecoPunchLog(Base):
    __tablename__ = 'zkteco_punch_logs'

    id = Column(Integer, primary_key=True)
    # External ZKTeco transaction id for idempotency
    external_id = Column(Integer, unique=True, nullable=True)
    emp_code = Column(String(50), nullable=False)
    punch_time = Column(DateTime(timezone=True), nullable=False)
    punch_state = Column(String(5), nullable=True)
    device_id = Column(String(100), nullable=True)
    terminal_sn = Column(String(100), nullable=True)
    terminal_alias = Column(String(200), nullable=True)
    area_alias = Column(String(200), nullable=True)
    upload_time = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(50), nullable=True)
    processed = Column(Boolean, default=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    user_id = Column(String(100), nullable=True)  # Discord User ID resolved
    error_message = Column(Text, nullable=True)
    raw_data = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: get_ist_now())

    __table_args__ = (
        Index('idx_zk_emp_time', 'emp_code', 'punch_time'),
    )

class WFHRequest(Base):
    """Model for Work From Home permission requests"""
    __tablename__ = 'wfh_requests'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    reason = Column(Text, nullable=False)  # Reason for WFH request
    request_type = Column(String(50), default='temporary')  # temporary, permanent, emergency
    
    # Date range for WFH (optional for permanent requests)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    
    # Status tracking
    status = Column(String(50), default='pending')  # pending, approved, rejected
    approved_by = Column(String(100), nullable=True)  # Discord User ID of approver
    rejection_reason = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_wfh_user_id', 'user_id'),
        Index('idx_wfh_status', 'status'),
        Index('idx_wfh_user_status', 'user_id', 'status'),
    )
    
    def get_user_name(self, session):
        """Get display name for user"""
        return get_user_display_name(session, self.user_id)
    
    def get_approved_by_name(self, session):
        """Get display name for approver"""
        return get_user_display_name(session, self.approved_by)
    
    def get_duration_days(self):
        """Calculate duration in days for temporary requests"""
        if self.start_date is not None and self.end_date is not None:
            return (self.end_date - self.start_date).days + 1
        return 0
    
    def is_active(self):
        """Check if WFH request is currently active"""
        if self.status != 'approved':
            return False
        if self.request_type == 'permanent':
            return True
        if self.start_date is not None and self.end_date is not None:
            today = get_ist_now().date()
            return self.start_date <= today <= self.end_date
        return False

# Gamification Models
class UserPoints(Base):
    __tablename__ = 'user_points'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100))  # Discord User ID
    points = Column(Integer, default=0)
    level = Column(Integer, default=1)
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)

class Reward(Base):
    __tablename__ = 'rewards'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(200))
    description = Column(Text)
    points_required = Column(Integer)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    redemptions = relationship("RewardRedemption", back_populates="reward", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Reward(id={self.id}, name='{self.name}', points={self.points_required})>"

class RewardRedemption(Base):
    """Model to track individual reward redemptions for history tracking"""
    __tablename__ = 'reward_redemptions'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    reward_id = Column(Integer, ForeignKey('rewards.id'), nullable=False)
    points_spent = Column(Integer, nullable=False)
    
    # Redemption details
    status = Column(String(50), default='redeemed')  # redeemed, fulfilled, cancelled
    redeemed_via = Column(String(50), default='web')  # web, discord_bot
    
    # Fulfillment tracking
    fulfilled_by = Column(String(100), nullable=True)  # Admin who fulfilled the reward
    fulfillment_notes = Column(Text, nullable=True)
    fulfilled_at = Column(DateTime(timezone=True), nullable=True)
    
    # Timestamps
    redeemed_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    reward = relationship("Reward", back_populates="redemptions")
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_redemption_user_id', 'user_id'),
        Index('idx_redemption_reward_id', 'reward_id'),
        Index('idx_redemption_redeemed_at', 'redeemed_at'),
        Index('idx_redemption_user_reward', 'user_id', 'reward_id'),  # Composite index
    )
    
    def get_user_name(self, session):
        """Get display name for user who redeemed"""
        if self.user_id is not None and self.user_id != "":
            return get_user_display_name(session, self.user_id)
        return None
    
    def get_fulfilled_by_name(self, session):
        """Get display name for admin who fulfilled"""
        if self.fulfilled_by is not None and self.fulfilled_by != "":
            return get_user_display_name(session, self.fulfilled_by)
        return None
    
    def get_status_display(self):
        """Get human-readable status"""
        status_mapping = {
            'redeemed': 'Redeemed',
            'fulfilled': 'Fulfilled',
            'cancelled': 'Cancelled'
        }
        return status_mapping.get(self.status, self.status.title())
    
    def get_status_color(self):
        """Get color for status display"""
        color_mapping = {
            'redeemed': 'blue',
            'fulfilled': 'green',
            'cancelled': 'red'
        }
        return color_mapping.get(self.status, 'gray')
    
    def __repr__(self):
        return f"<RewardRedemption(id={self.id}, user_id='{self.user_id}', reward_id={self.reward_id}, points={self.points_spent})>"

# Social Activity Models for Fun Interactions
class SocialActivity(Base):
    """Model to define social activities and their point costs"""
    __tablename__ = 'social_activities'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)  # e.g., 'hug', 'chocolate', 'coffee'
    display_name = Column(String(100), nullable=False)  # e.g., 'Warm Hug', 'Sweet Chocolate'
    description = Column(Text, nullable=True)  # Description of the activity
    emoji = Column(String(20), nullable=False)  # Emoji for the activity
    points_cost = Column(Integer, default=2)  # Points required to send
    is_active = Column(Boolean, default=True)  # Can be enabled/disabled
    category = Column(String(50), default='general')  # Category: general, food, emotion, etc.
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    def __repr__(self):
        return f"<SocialActivity(name='{self.name}', cost={self.points_cost})>"

class SocialActivityLog(Base):
    """Model to log social activity transactions between users"""
    __tablename__ = 'social_activity_logs'
    
    id = Column(Integer, primary_key=True)
    activity_id = Column(Integer, ForeignKey('social_activities.id'), nullable=False)
    sender_id = Column(String(100), nullable=False)  # Discord User ID of sender
    recipient_id = Column(String(100), nullable=False)  # Discord User ID of recipient
    points_spent = Column(Integer, nullable=False)  # Points deducted from sender
    message = Column(Text, nullable=True)  # Optional custom message
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    
    # Relationships
    activity = relationship("SocialActivity", foreign_keys=[activity_id])
    
    def get_sender_name(self, session):
        """Get display name for sender"""
        return get_user_display_name(session, self.sender_id)
    
    def get_recipient_name(self, session):
        """Get display name for recipient"""
        return get_user_display_name(session, self.recipient_id)
    
    def __repr__(self):
        return f"<SocialActivityLog(activity={self.activity_id}, sender={self.sender_id}, recipient={self.recipient_id})>"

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
    timestamp = Column(DateTime(timezone=True), default=get_ist_now)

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
    role = Column(String(50), nullable=False, default='employee')  # Legacy role field (admin, hr, manager, employee)
    # NEW: Multi-role system (roles are now managed via UserRole table)
    
    # Work information (now available for bot)
    department = Column(String(100), nullable=True)  # Employee department
    join_date = Column(Date, nullable=True)  # Employment start date
    salary = Column(Float, nullable=True)  # Annual salary
    
    # Personal information (for celebrations)
    birth_date = Column(Date, nullable=True)  # Birthday for celebrations
    
    # Discord profile information
    avatar_url = Column(String(500), nullable=True)  # Discord avatar URL
    
    # ENHANCED: Essential Employee Information Fields
    # Personal Details
    employee_id = Column(String(50), nullable=True, unique=True)  # Company employee ID (e.g., MM001)
    gender = Column(String(20), nullable=True)  # Gender
    marital_status = Column(String(20), nullable=True)  # Single, Married, etc.
    nationality = Column(String(100), nullable=True)  # Nationality
    phone_number = Column(String(20), nullable=True)  # Primary phone number
    emergency_contact_name = Column(String(200), nullable=True)  # Emergency contact name
    emergency_contact_phone = Column(String(20), nullable=True)  # Emergency contact phone
    emergency_contact_relation = Column(String(100), nullable=True)  # Relationship to emergency contact
    
    # Address Information
    current_address_line1 = Column(String(200), nullable=True)  # Current address line 1
    current_address_line2 = Column(String(200), nullable=True)  # Current address line 2
    current_city = Column(String(100), nullable=True)  # Current city
    current_state = Column(String(100), nullable=True)  # Current state
    current_country = Column(String(100), nullable=True)  # Current country
    current_postal_code = Column(String(20), nullable=True)  # Current postal code
    
    permanent_address_line1 = Column(String(200), nullable=True)  # Permanent address line 1
    permanent_address_line2 = Column(String(200), nullable=True)  # Permanent address line 2
    permanent_city = Column(String(100), nullable=True)  # Permanent city
    permanent_state = Column(String(100), nullable=True)  # Permanent state
    permanent_country = Column(String(100), nullable=True)  # Permanent country
    permanent_postal_code = Column(String(20), nullable=True)  # Permanent postal code
    same_as_current_address = Column(Boolean, default=False)  # If permanent same as current
    
    # Banking Information
    bank_name = Column(String(100), nullable=True)  # Bank name
    bank_account_number = Column(String(50), nullable=True)  # Bank account number
    bank_account_holder_name = Column(String(200), nullable=True)  # Account holder name
    ifsc_code = Column(String(20), nullable=True)  # IFSC code
    branch_name = Column(String(200), nullable=True)  # Bank branch name
    
    # Government ID Information
    aadhar_number = Column(String(20), nullable=True)  # Aadhar card number
    pan_number = Column(String(20), nullable=True)  # PAN card number
    passport_number = Column(String(20), nullable=True)  # Passport number
    voter_id_number = Column(String(50), nullable=True)  # Voter ID number
    
    # Professional Information
    designation = Column(String(100), nullable=True)  # Job designation/title
    employee_type = Column(String(50), default='full_time')  # full_time, part_time, contract, intern
    reporting_manager_id = Column(String(100), nullable=True)  # Discord ID of reporting manager
    work_location = Column(String(200), nullable=True)  # Work location/office
    probation_period_months = Column(Integer, nullable=True)  # Probation period in months
    confirmation_date = Column(Date, nullable=True)  # Date of confirmation after probation
    probation_completed = Column(Boolean, default=False)  # Whether probation period is completed
    
    # Educational Information
    highest_qualification = Column(String(100), nullable=True)  # Highest education qualification
    university_college = Column(String(200), nullable=True)  # University/College name
    graduation_year = Column(Integer, nullable=True)  # Year of graduation
    specialization = Column(String(200), nullable=True)  # Field of study/specialization
    
    # Additional Information
    blood_group = Column(String(10), nullable=True)  # Blood group
    medical_conditions = Column(Text, nullable=True)  # Any medical conditions (optional)
    skills = Column(Text, nullable=True)  # JSON array of skills
    certifications = Column(Text, nullable=True)  # JSON array of certifications
    previous_experience_years = Column(Float, nullable=True)  # Previous work experience in years
    previous_organisation = Column(String(200), nullable=True)  # Previous company/organisation
    background_verification_status = Column(String(50), nullable=True)  # Pending, Completed, Failed, etc.
    
    # Document Status (for tracking document submission)
    documents_submitted = Column(Text, nullable=True)  # JSON array of submitted documents
    documents_verified = Column(Text, nullable=True)  # JSON array of verified documents
    profile_completion_percentage = Column(Integer, default=0)  # Profile completion percentage
    
    # Work From Home (WFH) settings
    wfh_allowed = Column(Boolean, default=False)  # Whether employee can check-in/checkout from portal
    wfh_reason = Column(Text, nullable=True)  # Reason for WFH approval (emergency, permanent, etc.)
    wfh_approved_by = Column(String(100), nullable=True)  # Discord ID of who approved WFH
    wfh_approved_at = Column(DateTime(timezone=True), nullable=True)  # When WFH was approved
    wfh_valid_until = Column(DateTime(timezone=True), nullable=True)  # WFH permission expiry date (optional)
    
    # System fields
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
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
    
    # NEW: Helper methods for enhanced employee data
    def get_current_address(self):
        """Get formatted current address"""
        address_parts = []
        if self.current_address_line1:
            address_parts.append(self.current_address_line1)
        if self.current_address_line2:
            address_parts.append(self.current_address_line2)
        if self.current_city:
            address_parts.append(self.current_city)
        if self.current_state:
            address_parts.append(self.current_state)
        if self.current_country:
            address_parts.append(self.current_country)
        if self.current_postal_code:
            address_parts.append(self.current_postal_code)
        return ', '.join(address_parts) if address_parts else None
    
    def get_permanent_address(self):
        """Get formatted permanent address"""
        if self.same_as_current_address:
            return self.get_current_address()
        
        address_parts = []
        if self.permanent_address_line1:
            address_parts.append(self.permanent_address_line1)
        if self.permanent_address_line2:
            address_parts.append(self.permanent_address_line2)
        if self.permanent_city:
            address_parts.append(self.permanent_city)
        if self.permanent_state:
            address_parts.append(self.permanent_state)
        if self.permanent_country:
            address_parts.append(self.permanent_country)
        if self.permanent_postal_code:
            address_parts.append(self.permanent_postal_code)
        return ', '.join(address_parts) if address_parts else None
    
    def get_skills_list(self):
        """Get skills as a list"""
        import json
        if self.skills:
            try:
                return json.loads(self.skills)
            except:
                pass
        return []
    
    def set_skills_list(self, skills_list):
        """Set skills from a list"""
        import json
        self.skills = json.dumps(skills_list) if skills_list else None
    
    def get_certifications_list(self):
        """Get certifications as a list"""
        import json
        if self.certifications:
            try:
                return json.loads(self.certifications)
            except:
                pass
        return []
    
    def set_certifications_list(self, cert_list):
        """Set certifications from a list"""
        import json
        self.certifications = json.dumps(cert_list) if cert_list else None
    
    def get_documents_submitted_list(self):
        """Get submitted documents as a list"""
        import json
        if self.documents_submitted:
            try:
                return json.loads(self.documents_submitted)
            except:
                pass
        return []
    
    def get_documents_verified_list(self):
        """Get verified documents as a list"""
        import json
        if self.documents_verified:
            try:
                return json.loads(self.documents_verified)
            except:
                pass
        return []
    
    def calculate_profile_completion(self):
        """Calculate profile completion percentage"""
        total_fields = 0
        completed_fields = 0
        
        # Core required fields
        required_fields = [
            'name', 'email', 'phone_number', 'department', 'designation',
            'current_address_line1', 'current_city', 'current_state', 'current_country',
            'bank_name', 'bank_account_number', 'ifsc_code', 'aadhar_number', 'pan_number'
        ]
        
        for field in required_fields:
            total_fields += 1
            if getattr(self, field):
                completed_fields += 1
        
        # Optional but important fields (weighted less)
        optional_fields = [
            'birth_date', 'join_date', 'emergency_contact_name', 'emergency_contact_phone',
            'highest_qualification', 'blood_group', 'employee_id'
        ]
        
        for field in optional_fields:
            total_fields += 0.5  # Weight optional fields as 0.5
            if getattr(self, field):
                completed_fields += 0.5
        
        percentage = int((completed_fields / total_fields) * 100) if total_fields > 0 else 0
        self.profile_completion_percentage = percentage
        return percentage
    
    def get_reporting_manager_name(self, session):
        """Get reporting manager's name"""
        if self.reporting_manager_id:
            return get_user_display_name(session, self.reporting_manager_id)
        return None
    
    # Role management methods using simplified role system
    def get_role_display_name(self):
        """Get the display name for user's role"""
        try:
            from role_management import get_role_display_name
            return get_role_display_name(self.role)
        except ImportError:
            return self.role.replace('_', ' ').title()
    
    @property
    def is_management(self):
        """Check if user has management role"""
        return self.role in ['admin', 'management']
    
    @property
    def is_hr(self):
        """Check if user has HR permissions"""
        return self.role in ['admin', 'hr']
    
    @property
    def is_admin(self):
        """Check if user has admin permissions"""
        return self.role == 'admin'
    
    def can_access_feature(self, feature):
        """Check if user can access a specific feature"""
        try:
            from role_management import (can_access_hr_features, can_access_admin_panel, 
                                       can_manage_projects, can_manage_bug_reports, 
                                       can_view_reports, can_assign_tasks)
            
            feature_checks = {
                'hr_features': can_access_hr_features,
                'admin_panel': can_access_admin_panel,
                'manage_projects': can_manage_projects,
                'manage_bug_reports': can_manage_bug_reports,
                'view_reports': can_view_reports,
                'assign_tasks': can_assign_tasks,
            }
            
            check_function = feature_checks.get(feature)
            if check_function:
                return check_function(self.role)
            
            return False
        except ImportError:
            # Fallback to simple role checks
            if feature == 'hr_features':
                return self.role in ['admin', 'hr']
            elif feature == 'admin_panel':
                return self.role == 'admin'
            elif feature == 'manage_projects':
                return self.role in ['admin', 'management']
            elif feature == 'manage_bug_reports':
                return self.role in ['admin', 'management', 'developer', 'tester']
            elif feature == 'view_reports':
                return self.role in ['admin', 'management', 'hr']
            elif feature == 'assign_tasks':
                return self.role in ['admin', 'management']
            return False
    
    def get_assignable_roles(self):
        """Get list of roles this user can assign to others"""
        try:
            from role_management import get_available_roles_for_assignment
            return get_available_roles_for_assignment(self.role)
        except ImportError:
            if self.role == 'admin':
                return ['management', 'hr', 'developer', 'designer', 'tester', 'content_writer', 'employee']
            elif self.role == 'hr':
                return ['developer', 'designer', 'tester', 'content_writer', 'employee']
            elif self.role == 'management':
                return ['developer', 'designer', 'tester', 'content_writer', 'employee']
            return []
    
    def can_assign_role(self, target_role):
        """Check if user can assign a specific role"""
        try:
            from role_management import validate_role_assignment
            return validate_role_assignment(self.role, target_role)
        except ImportError:
            return target_role in self.get_assignable_roles()
    
    def to_csv_dict(self):
        """Convert user data to CSV-friendly dictionary"""
        return {
            'Employee ID': self.employee_id or '',

            'Full Name': self.real_name or self.name or '',
            'Display Name': self.name or '',
            'Email': self.email or '',
            'Phone Number': self.phone_number or '',
            'Department': self.department or '',
            'Designation': self.designation or '',
            'Employee Type': self.employee_type or '',
            'Reporting Manager': self.reporting_manager_id or '',
            'Join Date': self.join_date.strftime('%Y-%m-%d') if self.join_date else '',
            'Birth Date': self.birth_date.strftime('%Y-%m-%d') if self.birth_date else '',
            'Gender': self.gender or '',
            'Marital Status': self.marital_status or '',
            'Nationality': self.nationality or '',
            'Blood Group': self.blood_group or '',
            'Current Address': self.get_current_address() or '',
            'Permanent Address': self.get_permanent_address() or '',
            'Bank Name': self.bank_name or '',
            'Bank Account Number': self.bank_account_number or '',
            'Account Holder Name': self.bank_account_holder_name or '',
            'IFSC Code': self.ifsc_code or '',
            'Branch Name': self.branch_name or '',
            'Aadhar Number': self.aadhar_number or '',
            'PAN Number': self.pan_number or '',
            'Passport Number': self.passport_number or '',
            'Voter ID': self.voter_id_number or '',
            'Emergency Contact Name': self.emergency_contact_name or '',
            'Emergency Contact Phone': self.emergency_contact_phone or '',
            'Emergency Contact Relation': self.emergency_contact_relation or '',
            'Highest Qualification': self.highest_qualification or '',
            'University/College': self.university_college or '',
            'Graduation Year': str(self.graduation_year) if self.graduation_year else '',
            'Specialization': self.specialization or '',
            'Previous Experience (Years)': str(self.previous_experience_years) if self.previous_experience_years else '',
            'Previous Organisation': self.previous_organisation or '',
            'Background Verification Status': self.background_verification_status or '',
            'Skills': ', '.join(self.get_skills_list()),
            'Certifications': ', '.join(self.get_certifications_list()),
            'Work Location': self.work_location or '',
            'Probation Period (Months)': str(self.probation_period_months) if self.probation_period_months else '',
            'Confirmation Date': self.confirmation_date.strftime('%Y-%m-%d') if self.confirmation_date else '',
            'Salary': str(self.salary) if self.salary else '',
            'Status': 'Active' if self.is_active else 'Inactive',
            'Profile Completion': f"{self.profile_completion_percentage}%",
            'Created Date': self.created_at.strftime('%Y-%m-%d') if self.created_at else '',
            'Last Updated': self.updated_at.strftime('%Y-%m-%d') if self.updated_at else ''
        }
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_user_discord_id', 'discord_id'),
        Index('idx_user_email', 'email'),
        Index('idx_user_role', 'role'),
        Index('idx_user_active', 'is_active'),
        Index('idx_user_role_active', 'role', 'is_active'),  # Composite index
        Index('idx_user_employee_id', 'employee_id'),

        Index('idx_user_department', 'department'),
        Index('idx_user_reporting_manager', 'reporting_manager_id'),
    )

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
    
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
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
    
    @property
    def paid_days(self):
        """Get paid days from payroll data"""
        data = self.get_payroll_data()
        return data.get('paid_days', 30.0)
    
    @paid_days.setter
    def paid_days(self, value):
        """Set paid days in payroll data"""
        data = self.get_payroll_data()
        data['paid_days'] = float(value) if value else 30.0
        self.set_payroll_data(data)
    
    @property
    def lop_days(self):
        """Get LOP days from payroll data"""
        data = self.get_payroll_data()
        return data.get('lop_days', 0.0)
    
    @lop_days.setter
    def lop_days(self, value):
        """Set LOP days in payroll data"""
        data = self.get_payroll_data()
        data['lop_days'] = float(value) if value else 0.0
        self.set_payroll_data(data)

# Enhanced Salary Slip Models for detailed payroll management
class SalarySlipTemplate(Base):
    __tablename__ = 'salary_slip_templates'
    
    id = Column(Integer, primary_key=True)
    template_name = Column(String(100), nullable=False, default='Default Template')
    company_name = Column(String(200), nullable=False, default='Your Company Name')
    company_address = Column(Text, nullable=True)
    is_default = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)

class EmployeeSalaryDetails(Base):
    __tablename__ = 'employee_salary_details'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Can be either discord_id or regular user_id
    is_discord_id = Column(Boolean, default=True)  # Flag to indicate if user_id is a discord_id
    employee_id = Column(String(50), nullable=True)  # Company employee ID
    
    # Bank Details
    bank_name = Column(String(100), nullable=True)
    bank_account_number = Column(String(50), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    micr_code = Column(String(20), nullable=True)
    
    # Work Details
    designation = Column(String(100), nullable=True)
    
    # JSON Storage for Salary Components - More flexible for future additions
    earnings_data = Column(Text, nullable=True)  # JSON string for earnings components
    deductions_data = Column(Text, nullable=True)  # JSON string for deductions components
    
    # Quick access fields (calculated from JSON)
    gross_earnings = Column(Float, default=0.0)
    total_deductions = Column(Float, default=0.0)
    net_salary = Column(Float, default=0.0)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Database constraints and indexes
    __table_args__ = (
        # Composite index for user_id and is_discord_id
        Index('idx_user_id_type', 'user_id', 'is_discord_id'),
        # Unique constraint to prevent duplicates
        UniqueConstraint('user_id', 'is_discord_id', name='uq_user_id_type')
    )
    
    # Custom relationship that handles both types of IDs
    @property
    def user(self):
        from sqlalchemy.orm import object_session
        session = object_session(self)
        if session is None:
            return None
        
        if self.is_discord_id:
            return session.query(User).filter_by(discord_id=self.user_id).first()
        else:
            try:
                user_id_int = int(self.user_id)
                return session.query(User).filter_by(id=user_id_int).first()
            except (ValueError, TypeError):
                return None
    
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
        """Get earnings breakdown as a dictionary with formatted names for ALL fields"""
        earnings = self.get_earnings_data()
        
        # Field name mapping for known fields
        field_mapping = {
            'basic_salary': 'Basic Salary',
            'house_rent_allowance': 'House Rent Allowance',
            'conveyance_allowance': 'Conveyance Allowance',
            'medical_allowance': 'Medical Allowance',
            'special_allowance': 'Special Allowance',
            'other_allowances': 'Other Allowances',
            'bonus': 'Bonus',
            'arrear': 'Arrear',
            'incentive': 'Incentive'
        }
        
        breakdown = {}
        for field_name, value in earnings.items():
            # Use mapped name if available, otherwise format the field name
            if field_name in field_mapping:
                display_name = field_mapping[field_name]
            else:
                # Format custom field names: convert underscores to spaces and title case
                display_name = field_name.replace('_', ' ').title()
            
            breakdown[display_name] = value
        
        return breakdown
    
    def get_deductions_breakdown(self):
        """Get deductions breakdown as a dictionary with formatted names for ALL fields"""
        deductions = self.get_deductions_data()
        
        # Field name mapping for known fields
        field_mapping = {
            'provident_fund': 'Provident Fund',
            'esi': 'ESI',
            'income_tax': 'Income Tax',
            'tds': 'TDS',
            'professional_tax': 'Professional Tax',
            'loan_deduction': 'Loan Deduction',
            'other_deductions': 'Other Deductions'
        }
        
        breakdown = {}
        for field_name, value in deductions.items():
            # Use mapped name if available, otherwise format the field name
            if field_name in field_mapping:
                display_name = field_mapping[field_name]
            else:
                # Format custom field names: convert underscores to spaces and title case
                display_name = field_name.replace('_', ' ').title()
            
            breakdown[display_name] = value
        
        return breakdown

class SalarySlip(Base):
    __tablename__ = 'salary_slips'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Can be either discord_id or regular user_id
    is_discord_id = Column(Boolean, default=True)  # Flag to indicate if user_id is a discord_id
    employee_salary_details_id = Column(Integer, ForeignKey('employee_salary_details.id'), nullable=False)
    
    # Pay period details
    pay_period_month = Column(Integer, nullable=False)
    pay_period_year = Column(Integer, nullable=False)
    pay_date = Column(Date, nullable=False)
    
    # Attendance details
    paid_days = Column(Float, default=30.0)
    lop_days = Column(Float, default=0.0)
    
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
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Custom relationship that handles both types of IDs
    @property
    def user(self):
        from sqlalchemy.orm import object_session
        session = object_session(self)
        if session is None:
            return None
        
        if self.is_discord_id:
            return session.query(User).filter_by(discord_id=self.user_id).first()
        else:
            try:
                user_id_int = int(self.user_id)
                return session.query(User).filter_by(id=user_id_int).first()
            except (ValueError, TypeError):
                return None
    
    # Relationship to employee details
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
        """Get earnings breakdown with formatted names from JSON data for earnings fields only"""
        earnings = self.get_earnings_data()
        
        # Check if the data has the new structure with order information
        if isinstance(earnings, dict) and 'data' in earnings and 'order' in earnings:
            # New structure with order information
            earnings_data = earnings['data']
            order_info = earnings['order']
        
            # Field name mapping for known earnings fields ONLY
            field_mapping = {
                'basic_salary': 'Basic Salary',
                'house_rent_allowance': 'House Rent Allowance',
                'conveyance_allowance': 'Conveyance Allowance',
                'medical_allowance': 'Medical Allowance',
                'special_allowance': 'Special Allowance',
                'other_allowances': 'Other Allowances',
                'bonus': 'Bonus',
                'arrear': 'Arrear',
                'incentive': 'Incentive',
                'overtime_allowance': 'Overtime Allowance',
                'performance_bonus': 'Performance Bonus',
                'travel_allowance': 'Travel Allowance',
                'meal_allowance': 'Meal Allowance'
            }
            
            # Fields to exclude (metadata and non-earnings fields)
            excluded_fields = {
                'last_updated_by', 'last_updated_at', 'processed_by', 'processed_date', 
                'payment_date', 'paid_by', 'created_at', 'updated_at', 'status',
                'id', 'user_id', 'generated_by', 'employee_salary_details_id',
                'pay_period_month', 'pay_period_year', 'paid_days', 'lop_days',
                    'gross_earnings', 'total_deductions', 'net_salary', 'selected_value'
                }
                
            # Create ordered breakdown using the order information
            breakdown = {}
            
            # First, add items in the specified order
            for order_item in order_info:
                field_name = order_item.get('field')
                if field_name in earnings_data:
                    value = earnings_data[field_name]
                    # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
                    if value is None or value == '':
                        continue
                    
                    # Use mapped name if available, otherwise format the field name
                    if field_name in field_mapping:
                        display_name = field_mapping[field_name]
                    else:
                        # Format custom field names: convert underscores to spaces and title case
                        display_name = field_name.replace('_', ' ').title()
                    
                    breakdown[display_name] = value
            
            # Then add any remaining items that weren't in the order (for backward compatibility)
            for field_name, value in earnings_data.items():
                # Skip excluded fields and any field that looks like metadata
                if (field_name.lower() in excluded_fields or 
                    field_name.startswith('_') or 
                    field_name.endswith('_at') or 
                    field_name.endswith('_by') or
                    field_name.endswith('_date') or
                    not isinstance(value, (int, float))):
                    continue
                
                # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
                if value is None or value == '':
                    continue
                
                # Use mapped name if available, otherwise format the field name
                if field_name in field_mapping:
                    display_name = field_mapping[field_name]
                else:
                    # Format custom field names: convert underscores to spaces and title case
                    display_name = field_name.replace('_', ' ').title()
                
                # Only add if not already in breakdown (to avoid duplicates)
                if display_name not in breakdown:
                    breakdown[display_name] = value
            
                return breakdown
        else:
            # Legacy structure - use the old method
            # Field name mapping for known earnings fields ONLY
            field_mapping = {
                'basic_salary': 'Basic Salary',
                'house_rent_allowance': 'House Rent Allowance',
                'conveyance_allowance': 'Conveyance Allowance',
                'medical_allowance': 'Medical Allowance',
                'special_allowance': 'Special Allowance',
                'other_allowances': 'Other Allowances',
                'bonus': 'Bonus',
                'arrear': 'Arrear',
                'incentive': 'Incentive',
                'overtime_allowance': 'Overtime Allowance',
                'performance_bonus': 'Performance Bonus',
                'travel_allowance': 'Travel Allowance',
                'meal_allowance': 'Meal Allowance'
            }
            
            # Fields to exclude (metadata and non-earnings fields)
            excluded_fields = {
                'last_updated_by', 'last_updated_at', 'processed_by', 'processed_date', 
                'payment_date', 'paid_by', 'created_at', 'updated_at', 'status',
                'id', 'user_id', 'generated_by', 'employee_salary_details_id',
                'pay_period_month', 'pay_period_year', 'paid_days', 'lop_days',
                'gross_earnings', 'total_deductions', 'net_salary', 'selected_value'
        }
        
        breakdown = {}
        for field_name, value in earnings.items():
            # Skip excluded fields and any field that looks like metadata
            if (field_name.lower() in excluded_fields or 
                field_name.startswith('_') or 
                field_name.endswith('_at') or 
                field_name.endswith('_by') or
                field_name.endswith('_date') or
                not isinstance(value, (int, float))):
                continue
            
            # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
            if value is None or value == '':
                continue
                
            # Use mapped name if available, otherwise format the field name
            if field_name in field_mapping:
                display_name = field_mapping[field_name]
            else:
                # Format custom field names: convert underscores to spaces and title case
                display_name = field_name.replace('_', ' ').title()
            
            breakdown[display_name] = value
        
        return breakdown
    
    def get_deductions_breakdown(self):
        """Get deductions breakdown with formatted names from JSON data for deductions fields only"""
        deductions = self.get_deductions_data()
        
        # Check if the data has the new structure with order information
        if isinstance(deductions, dict) and 'data' in deductions and 'order' in deductions:
            # New structure with order information
            deductions_data = deductions['data']
            order_info = deductions['order']
            
            # Field name mapping for known deductions fields ONLY
            field_mapping = {
                'provident_fund': 'Provident Fund',
                'esi': 'ESI',
                'income_tax': 'Income Tax',
                'tds': 'TDS',
                'professional_tax': 'Professional Tax',
                'loan_deduction': 'Loan Deduction',
                'other_deductions': 'Other Deductions',
                'advance_deduction': 'Advance Deduction',
                'insurance_deduction': 'Insurance Deduction',
                'late_deduction': 'Late Coming Deduction'
            }
            
            # Fields to exclude (metadata and non-deductions fields)
            excluded_fields = {
                'last_updated_by', 'last_updated_at', 'processed_by', 'processed_date', 
                'payment_date', 'paid_by', 'created_at', 'updated_at', 'status',
                'id', 'user_id', 'generated_by', 'employee_salary_details_id',
                'pay_period_month', 'pay_period_year', 'paid_days', 'lop_days',
                'gross_earnings', 'total_deductions', 'net_salary'
            }
            
            # Create ordered breakdown using the order information
            breakdown = {}
            
            # First, add items in the specified order
            for order_item in order_info:
                field_name = order_item.get('field')
                if field_name in deductions_data:
                    value = deductions_data[field_name]
                    # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
                    if value is None or value == '':
                        continue
                    
                    # Use mapped name if available, otherwise format the field name
                    if field_name in field_mapping:
                        display_name = field_mapping[field_name]
                    else:
                        # Format custom field names: convert underscores to spaces and title case
                        display_name = field_name.replace('_', ' ').title()
                    
                    breakdown[display_name] = value
            
            # Then add any remaining items that weren't in the order (for backward compatibility)
            for field_name, value in deductions_data.items():
                # Skip excluded fields and any field that looks like metadata
                if (field_name.lower() in excluded_fields or 
                    field_name.startswith('_') or 
                    field_name.endswith('_at') or 
                    field_name.endswith('_by') or
                    field_name.endswith('_date') or
                    not isinstance(value, (int, float))):
                    continue
                
                # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
                if value is None or value == '':
                    continue
                
                # Use mapped name if available, otherwise format the field name
                if field_name in field_mapping:
                    display_name = field_mapping[field_name]
                else:
                    # Format custom field names: convert underscores to spaces and title case
                    display_name = field_name.replace('_', ' ').title()
                
                # Only add if not already in breakdown (to avoid duplicates)
                if display_name not in breakdown:
                    breakdown[display_name] = value
            
            return breakdown
        else:
            # Legacy structure - use the old method
            # Field name mapping for known deductions fields ONLY
            field_mapping = {
                'provident_fund': 'Provident Fund',
                'esi': 'ESI',
                'income_tax': 'Income Tax',
                'tds': 'TDS',
                'professional_tax': 'Professional Tax',
                'loan_deduction': 'Loan Deduction',
                'other_deductions': 'Other Deductions',
                'advance_deduction': 'Advance Deduction',
                'insurance_deduction': 'Insurance Deduction',
                'late_deduction': 'Late Coming Deduction'
            }
            
            # Fields to exclude (metadata and non-deductions fields)
            excluded_fields = {
                'last_updated_by', 'last_updated_at', 'processed_by', 'processed_date', 
                'payment_date', 'paid_by', 'created_at', 'updated_at', 'status',
                'id', 'user_id', 'generated_by', 'employee_salary_details_id',
                'pay_period_month', 'pay_period_year', 'paid_days', 'lop_days',
                'gross_earnings', 'total_deductions', 'net_salary'
            }
            
            breakdown = {}
            for field_name, value in deductions.items():
                # Skip excluded fields and any field that looks like metadata
                if (field_name.lower() in excluded_fields or 
                    field_name.startswith('_') or 
                    field_name.endswith('_at') or 
                    field_name.endswith('_by') or
                    field_name.endswith('_date') or
                    not isinstance(value, (int, float))):
                    continue
                
                # Skip zero/empty values only if they're null, but show actual 0.0 values if entered
                if value is None or value == '':
                    continue
                    
                # Use mapped name if available, otherwise format the field name
                if field_name in field_mapping:
                    display_name = field_mapping[field_name]
                else:
                    # Format custom field names: convert underscores to spaces and title case
                    display_name = field_name.replace('_', ' ').title()
                
                breakdown[display_name] = value
            
            return breakdown

# Discord Message Queue Model
class DiscordMessage(Base):
    __tablename__ = 'discord_messages'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    message_type = Column(String(100), nullable=False)  # Type of message (task_assigned, leave_status, etc.)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    embed_data = Column(Text, nullable=True)  # JSON string for Discord embed data
    priority = Column(String(20), default='normal')  # normal, high, urgent
    
    # Status tracking
    sent = Column(Boolean, default=False)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    
    def __repr__(self):
        return f"<DiscordMessage(id={self.id}, user_id={self.user_id}, type={self.message_type}, sent={self.sent})>"

# Web App Notifications System
class WebNotification(Base):
    """Model for web app notifications shown to users in the interface"""
    __tablename__ = 'web_notifications'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(100), nullable=False)  # task, leave, reward, system, social, etc.
    priority = Column(String(20), default='normal')  # low, normal, high, urgent
    
    # Visual properties
    icon = Column(String(50), nullable=True)  # Icon name or emoji
    color = Column(String(20), default='blue')  # blue, green, red, yellow, purple, etc.
    
    # Action properties
    action_url = Column(String(500), nullable=True)  # URL to navigate when clicked
    action_text = Column(String(100), nullable=True)  # Text for action button
    
    # Status tracking
    is_read = Column(Boolean, default=False)
    is_dismissed = Column(Boolean, default=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)  # Auto-expire notifications
    
    # Metadata
    source = Column(String(100), default='system')  # system, discord, user, etc.
    related_id = Column(String(100), nullable=True)  # ID of related object (task_id, leave_id, etc.)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    read_at = Column(DateTime(timezone=True), nullable=True)
    dismissed_at = Column(DateTime(timezone=True), nullable=True)

    def __repr__(self):
        return f'<WebNotification {self.id}: {self.title} to {self.user_id}>'
    
    def mark_as_read(self):
        """Mark notification as read"""
        if not self.is_read:
            self.is_read = True
            self.read_at = get_ist_now()
    
    def dismiss(self):
        """Dismiss notification"""
        if not self.is_dismissed:
            self.is_dismissed = True
            self.dismissed_at = get_ist_now()
    
    def is_expired(self):
        """Check if notification has expired"""
        if self.expires_at:
            return get_ist_now() > self.expires_at
        return False
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_notification_user_id', 'user_id'),
        Index('idx_notification_is_read', 'is_read'),
        Index('idx_notification_created_at', 'created_at'),
        Index('idx_notification_user_unread', 'user_id', 'is_read'),  # Composite
        Index('idx_notification_expires_at', 'expires_at'),
    )

class NotificationPreference(Base):
    """Model for user notification preferences"""
    __tablename__ = 'notification_preferences'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(String(100), nullable=False, unique=True)  # Discord User ID
    
    # Web notification preferences
    web_enabled = Column(Boolean, default=True)
    web_tasks = Column(Boolean, default=True)
    web_leaves = Column(Boolean, default=True)
    web_rewards = Column(Boolean, default=True)
    web_social = Column(Boolean, default=True)
    web_system = Column(Boolean, default=True)
    
    # Discord notification preferences
    discord_enabled = Column(Boolean, default=True)
    discord_tasks = Column(Boolean, default=True)
    discord_leaves = Column(Boolean, default=True)
    discord_rewards = Column(Boolean, default=True)
    discord_social = Column(Boolean, default=True)
    discord_system = Column(Boolean, default=False)
    
    # Email notification preferences (for future)
    email_enabled = Column(Boolean, default=False)
    email_tasks = Column(Boolean, default=False)
    email_leaves = Column(Boolean, default=True)
    email_rewards = Column(Boolean, default=False)
    email_social = Column(Boolean, default=False)
    email_system = Column(Boolean, default=True)
    
    # Notification timing
    quiet_hours_enabled = Column(Boolean, default=False)
    quiet_hours_start = Column(String(5), default='22:00')  # 24-hour format
    quiet_hours_end = Column(String(5), default='08:00')
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)

    def __repr__(self):
        return f'<NotificationPreference for user {self.user_id}>'
    
    def should_send_web_notification(self, notification_type):
        """Check if web notification should be sent for this type"""
        if not self.web_enabled:
            return False
        
        type_mapping = {
            'task': self.web_tasks,
            'leave': self.web_leaves,
            'reward': self.web_rewards,
            'social': self.web_social,
            'system': self.web_system
        }
        
        return type_mapping.get(notification_type, True)
    
    def should_send_discord_notification(self, notification_type):
        """Check if Discord notification should be sent for this type"""
        if not self.discord_enabled:
            return False
        
        type_mapping = {
            'task': self.discord_tasks,
            'leave': self.discord_leaves,
            'reward': self.discord_rewards,
            'social': self.discord_social,
            'system': self.discord_system
        }
        
        return type_mapping.get(notification_type, True)

# Helper functions for salary slip management
def get_or_create_employee_salary_details(session, user_id):
    """Get or create employee salary details record"""
    # Validate user_id
    if not user_id or str(user_id).strip() == '' or str(user_id).lower() == 'none':
        raise ValueError("Invalid user_id provided")
    
    user_id_str = str(user_id)
    
    # First try to find user by discord_id
    user = session.query(User).filter_by(discord_id=user_id_str).first()
    is_discord_id = True
    
    if user is None:
        # If not found, try to find by actual user ID
        try:
            user_id_int = int(user_id_str)
            user = session.query(User).filter_by(id=user_id_int).first()
            is_discord_id = False
        except ValueError:
            user = None
    
    if user is None:
        raise ValueError(f"User not found for ID: {user_id_str}")
    
    # Use the appropriate ID for lookup and storage
    lookup_id = user.discord_id if is_discord_id else str(user.id)
    
    # Try to find existing salary details with either ID type
    details = session.query(EmployeeSalaryDetails).filter(
        or_(
            and_(
                EmployeeSalaryDetails.user_id == user.discord_id,
                EmployeeSalaryDetails.is_discord_id.is_(True)
            ),
            and_(
                EmployeeSalaryDetails.user_id == str(user.id),
                EmployeeSalaryDetails.is_discord_id.is_(False)
            )
        )
    ).first()
    
    if not details:
        # Create new salary details with the appropriate ID type
        details = EmployeeSalaryDetails(
            user_id=lookup_id,
            is_discord_id=is_discord_id,
            employee_id=user.employee_id,  # Copy employee ID from user
            designation=user.designation,  # Copy designation from user
            bank_name=user.bank_name,  # Copy bank details from user
            bank_account_number=user.bank_account_number,
            ifsc_code=user.ifsc_code
        )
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
def get_user_display_name(session, user_id):
    """Get display name for a user ID (can be either discord_id or regular user_id)"""
    if not user_id:
        return "Unknown User"
    
    # First try to find user by discord_id
    user = session.query(User).filter_by(discord_id=str(user_id)).first()
    if user:
        return user.display_name
    
    # If not found by discord_id, try to find by regular user_id
    try:
        user_id_int = int(user_id)
        user = session.query(User).filter_by(id=user_id_int).first()
        if user:
            return user.display_name
    except (ValueError, TypeError):
        pass
    
    # If still not found, return a generic name
    return f"User #{user_id}"

def get_user_by_discord_id(session, discord_id):
    """Get user by Discord ID"""
    if not discord_id:
        return None
    return session.query(User).filter_by(discord_id=str(discord_id)).first()

def get_or_create_user_leave_balance(session, user_id, year=None):
    """Get or create user leave balance for a specific year according to MODEXYS policy"""
    if year is None:
        from datetime import datetime
        year = datetime.now().year
    
    # Try to find existing balance
    balance = session.query(UserLeaveBalance).filter_by(
        user_id=str(user_id), 
        year=year
    ).first()
    
    if not balance:
        # Create new balance record with MODEXYS policy defaults
        balance = UserLeaveBalance(
            user_id=str(user_id),
            year=year,
            # EL/PL: 10 days per year
            earned_leaves_allocated=10.0,
            earned_leaves_used=0.0,
            earned_leaves_pending=0.0,
            earned_leaves_carried_forward=0.0,
            # CL: 7 days per year
            casual_leaves_allocated=7.0,
            casual_leaves_used=0.0,
            casual_leaves_pending=0.0,
            # SL: 7 days per year
            sick_leaves_allocated=7.0,
            sick_leaves_used=0.0,
            sick_leaves_pending=0.0,
            # Comp-Off and LWP
            comp_off_available=0.0,
            comp_off_used=0.0,
            lwp_days_used=0,
            # Attendance tracking
            monthly_attendance_percentage=0.0
        )
        session.add(balance)
        session.flush()  # Flush to get the ID without committing
    
    return balance

def get_suggested_carry_forward(session, user_id, year):
    """
    Calculate suggested carry-forward amount from previous year's unused EL
    Returns the suggested carry-forward (max 7 days as per policy)
    Returns None if no previous year data exists
    """
    previous_year = year - 1
    prev_balance = session.query(UserLeaveBalance).filter_by(
        user_id=str(user_id),
        year=previous_year
    ).first()
    
    if not prev_balance:
        return None
    
    # Calculate unused EL from previous year
    # Remaining = (allocated + carried_forward) - used - pending
    total_available = prev_balance.earned_leaves_allocated + prev_balance.earned_leaves_carried_forward
    unused_el = total_available - prev_balance.earned_leaves_used - prev_balance.earned_leaves_pending
    
    # Policy: Maximum 7 days can be carried forward
    suggested = min(unused_el, 7.0)
    
    # Only return if there's something to carry forward
    if suggested > 0:
        return round(suggested, 1)
    
    return 0.0

def update_leave_balance_on_request(session, user_id, leave_type, days, year=None):
    """Update leave balance when a leave request is submitted"""
    balance = get_or_create_user_leave_balance(session, user_id, year)
    balance.add_pending_leave(leave_type, days)
    balance.updated_at = get_ist_now()
    return balance

def update_leave_balance_on_approval(session, user_id, leave_type, days, year=None):
    """Update leave balance when a leave request is approved"""
    balance = get_or_create_user_leave_balance(session, user_id, year)
    balance.approve_leave(leave_type, days)
    balance.updated_at = get_ist_now()
    return balance

def update_leave_balance_on_rejection(session, user_id, leave_type, days, year=None):
    """Update leave balance when a leave request is rejected"""
    balance = get_or_create_user_leave_balance(session, user_id, year)
    balance.reject_leave(leave_type, days)
    balance.updated_at = get_ist_now()
    return balance


def migrate_existing_leave_data(session):
    """
    Migration function to populate UserLeaveBalance from existing LeaveRequest data
    This should be run once to migrate existing data to the new MODEXYS policy structure
    """
    from datetime import datetime
    current_year = datetime.now().year
    
    print("Starting leave balance migration to MODEXYS policy...")
    
    # Get all unique users who have made leave requests
    users_with_leaves = session.query(LeaveRequest.user_id).distinct().all()
    
    for (user_id,) in users_with_leaves:
        if not user_id:
            continue
            
        print(f"Migrating data for user: {user_id}")
        
        # Get unique years from leave requests
        leave_years = set()
        all_requests = session.query(LeaveRequest).filter_by(user_id=user_id).all()
        for req in all_requests:
            if req.start_date:
                leave_years.add(req.start_date.year)
        
        # Ensure current year is included
        leave_years.add(current_year)
        
        for year in leave_years:
            # Get or create balance for this year
            balance = get_or_create_user_leave_balance(session, user_id, year)
            
            # Calculate used and pending leaves for this year by leave type
            year_requests = session.query(LeaveRequest).filter(
                LeaveRequest.user_id == user_id,
                LeaveRequest.start_date >= datetime(year, 1, 1),
                LeaveRequest.start_date < datetime(year + 1, 1, 1)
            ).all()
            
            # Initialize counters for each leave type
            earned_used = 0
            earned_pending = 0
            casual_used = 0
            casual_pending = 0
            sick_used = 0
            sick_pending = 0
            comp_off_used = 0
            lwp_used = 0
            
            for request in year_requests:
                duration = request.get_duration_days()
                leave_type = request.leave_type or 'annual'  # Default to annual for old records
                
                # Map old leave types to new ones
                if leave_type in ['annual', 'personal', 'emergency']:
                    leave_type = 'earned_leave'
                elif leave_type == 'sick':
                    leave_type = 'sick_leave'
                elif leave_type == 'comp_off':
                    leave_type = 'comp_off'
                elif leave_type == 'lwp':
                    leave_type = 'lwp'
                else:
                    leave_type = 'earned_leave'  # Default fallback
                
                if request.status == 'approved':
                    if leave_type == 'earned_leave':
                        earned_used += duration
                    elif leave_type == 'casual_leave':
                        casual_used += duration
                    elif leave_type == 'sick_leave':
                        sick_used += duration
                    elif leave_type == 'comp_off':
                        comp_off_used += duration
                    elif leave_type == 'lwp':
                        lwp_used += duration
                elif request.status == 'pending':
                    if leave_type == 'earned_leave':
                        earned_pending += duration
                    elif leave_type == 'casual_leave':
                        casual_pending += duration
                    elif leave_type == 'sick_leave':
                        sick_pending += duration
            
            # Update the balance with new structure
            balance.earned_leaves_used = earned_used
            balance.earned_leaves_pending = earned_pending
            balance.casual_leaves_used = casual_used
            balance.casual_leaves_pending = casual_pending
            balance.sick_leaves_used = sick_used
            balance.sick_leaves_pending = sick_pending
            balance.comp_off_used = comp_off_used
            balance.lwp_days_used = lwp_used
            balance.updated_at = get_ist_now()
            
            print(f"  Year {year}: EL(Used={earned_used}, Pending={earned_pending}), CL(Used={casual_used}, Pending={casual_pending}), SL(Used={sick_used}, Pending={sick_pending}), CompOff={comp_off_used}, LWP={lwp_used}")
    
    session.commit()
    print("Leave balance migration to MODEXYS policy completed!")

def create_tables():
    """Create all database tables"""
    database_url = os.getenv('DATABASE_URL')
    
    if not database_url:
        # Use SQLite by default
        db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'hrbot.db')
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        database_url = f'sqlite:///{db_path}'
    else:
        # Handle Heroku postgres URL format
        if database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql://', 1)
    
    # Create engine for table creation
    engine = create_engine(database_url, echo=False)
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully!")
    
    # Initialize default data
    session = get_db_session()
    try:
        # Initialize social activities
        initialize_default_social_activities(session)
        print("Default social activities initialized!")
        
        # Initialize default departments
        initialize_default_departments(session)
        print("Default departments initialized!")
        
        # Update existing users with role display names (migration)
        migrate_legacy_roles(session)
        print("Legacy roles migrated!")
        
    except Exception as e:
        print(f"Error initializing default data: {e}")
    finally:
        session.close()

def migrate_legacy_roles(session):
    """
    Migration function to update existing users with the new role system
    Maps old roles to new ones
    """
    try:
        # Legacy role mapping to new simplified roles
        legacy_role_mapping = {
            'admin': 'founders',
            'management': 'management',
            'manager': 'management',
            'engineering_manager': 'management',
            'product_manager': 'management',
            'qa_manager': 'management',
            'senior_developer': 'developer',
            'junior_developer': 'developer',
            'frontend_developer': 'developer',
            'backend_developer': 'developer',
            'fullstack_developer': 'developer',
            'senior_tester': 'tester',
            'automation_tester': 'tester',
            'senior_designer': 'designer',
            'ui_designer': 'designer',
            'ux_designer': 'designer',
            'graphic_designer': 'designer',
            # Keep existing roles that match new system
            'founders': 'founders',
            'hr': 'hr',
            'developer': 'developer',
            'designer': 'designer',
            'tester': 'tester',
            'content_writer': 'content_writer',
            'employee': 'employee'
        }
        
        users = session.query(User).all()
        updated_count = 0
        
        for user in users:
            old_role = user.role
            
            # Map legacy roles to new roles
            if old_role in legacy_role_mapping:
                new_role = legacy_role_mapping[old_role]
                if new_role != old_role:
                    print(f"Updating user {user.name} role from '{old_role}' to '{new_role}'")
                    user.role = new_role
                    updated_count += 1
            
            # If role doesn't exist in new system, default to 'employee'
            elif old_role not in SOFTWARE_COMPANY_ROLES:
                print(f"Unknown role '{old_role}' for user {user.name}, defaulting to 'employee'")
                user.role = 'employee'
                updated_count += 1
        
        if updated_count > 0:
            session.commit()
            print(f"Updated {updated_count} user roles")
        else:
            print("No role updates needed")
            
    except Exception as e:
        session.rollback()
        print(f"Error during role migration: {e}")

def send_social_activity(session, activity_name, sender_id, recipient_id, custom_message=None):
    """
    Send a social activity from one user to another
    Returns (success, message, activity_log)
    """
    try:
        # Get the activity
        activity = session.query(SocialActivity).filter_by(name=activity_name, is_active=True).first()
        if not activity:
            return False, f"Activity '{activity_name}' not found or inactive", None
        
        # Check if sender has enough points
        sender_points = session.query(UserPoints).filter_by(user_id=sender_id).first()
        if not sender_points:
            sender_points = UserPoints(user_id=sender_id, points=0)
            session.add(sender_points)
            session.commit()
        
        if sender_points.points < activity.points_cost:
            return False, f"Insufficient points! You need {activity.points_cost} points but have {sender_points.points}", None
        
        # Deduct points from sender
        sender_points.points -= activity.points_cost
        
        # Create activity log
        activity_log = SocialActivityLog(
            activity_id=activity.id,
            sender_id=sender_id,
            recipient_id=recipient_id,
            points_spent=activity.points_cost,
            message=custom_message
        )
        
        session.add(activity_log)
        session.commit()
        
        return True, f"Successfully sent {activity.display_name}! {activity.points_cost} points deducted.", activity_log
        
    except Exception as e:
        session.rollback()
        return False, f"Error sending activity: {str(e)}", None

def get_user_social_stats(session, user_id):
    """Get social activity statistics for a user"""
    try:
        # Activities sent by user
        sent_count = session.query(SocialActivityLog).filter_by(sender_id=user_id).count()
        
        # Activities received by user
        received_count = session.query(SocialActivityLog).filter_by(recipient_id=user_id).count()
        
        # Total points spent on social activities
        from sqlalchemy import func
        total_spent_result = session.query(func.sum(SocialActivityLog.points_spent)).filter_by(sender_id=user_id).scalar()
        total_spent = total_spent_result or 0
        
        # Most popular activity sent
        from sqlalchemy import func
        popular_activity = session.query(
            SocialActivity.display_name,
            func.count(SocialActivityLog.id).label('count')
        ).join(SocialActivityLog).filter(
            SocialActivityLog.sender_id == user_id
        ).group_by(SocialActivity.id).order_by(func.count(SocialActivityLog.id).desc()).first()
        
        return {
            'sent_count': sent_count,
            'received_count': received_count,
            'total_points_spent': total_spent,
            'most_popular_activity': popular_activity.display_name if popular_activity else None,
            'popularity_count': popular_activity.count if popular_activity else 0
        }
        
    except Exception as e:
        return {
            'sent_count': 0,
            'received_count': 0,
            'total_points_spent': 0,
            'most_popular_activity': None,
            'popularity_count': 0
        }

def initialize_default_social_activities(session):
    """Initialize default social activities if they don't exist"""
    default_activities = [
        {
            'name': 'hug',
            'display_name': 'Warm Hug',
            'description': 'Send a virtual warm hug to brighten someone\'s day',
            'emoji': '🤗',
            'points_cost': 2,
            'category': 'emotion'
        },
        {
            'name': 'chocolate',
            'display_name': 'Sweet Chocolate',
            'description': 'Share some delicious virtual chocolate',
            'emoji': '🍫',
            'points_cost': 3,
            'category': 'food'
        },
        {
            'name': 'coffee',
            'display_name': 'Fresh Coffee',
            'description': 'Offer a cup of energizing coffee',
            'emoji': '☕',
            'points_cost': 2,
            'category': 'food'
        },
        {
            'name': 'flower',
            'display_name': 'Beautiful Flower',
            'description': 'Give a lovely flower to show appreciation',
            'emoji': '🌸',
            'points_cost': 3,
            'category': 'general'
        },
        {
            'name': 'cake',
            'display_name': 'Delicious Cake',
            'description': 'Share a slice of celebration cake',
            'emoji': '🍰',
            'points_cost': 5,
            'category': 'food'
        },
        {
            'name': 'highfive',
            'display_name': 'High Five',
            'description': 'Give an encouraging high five',
            'emoji': '🙏',
            'points_cost': 1,
            'category': 'emotion'
        },
        {
            'name': 'star',
            'display_name': 'Gold Star',
            'description': 'Award a shining gold star for excellence',
            'emoji': '⭐',
            'points_cost': 4,
            'category': 'general'
        },
        {
            'name': 'pizza',
            'display_name': 'Pizza Slice',
            'description': 'Share a tasty pizza slice',
            'emoji': '🍕',
            'points_cost': 4,
            'category': 'food'
        }
    ]
    
    for activity_data in default_activities:
        existing = session.query(SocialActivity).filter_by(name=activity_data['name']).first()
        if not existing:
            activity = SocialActivity(**activity_data)
            session.add(activity)
    
    session.commit()
    return len(default_activities)

# Web Notification Helper Functions
def create_web_notification(session, user_id, title, message, notification_type='system', 
                           priority='normal', icon=None, color='blue', action_url=None, 
                           action_text=None, expires_at=None, related_id=None):
    """Create a web notification for a user - always sends notifications regardless of preferences"""
    try:
        # Create notification without checking preferences - notifications always go to users
        notification = WebNotification(
            user_id=str(user_id),
            title=title,
            message=message,
            notification_type=notification_type,
            priority=priority,
            icon=icon,
            color=color,
            action_url=action_url,
            action_text=action_text,
            expires_at=expires_at,
            related_id=str(related_id) if related_id else None
        )
        
        session.add(notification)
        session.commit()
        
        logger.info(f"Created web notification for user {user_id}: {title}")
        return notification
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error creating web notification: {e}")
        return None

def get_or_create_notification_preferences(session, user_id):
    """Get or create notification preferences for a user"""
    preferences = session.query(NotificationPreference).filter_by(user_id=str(user_id)).first()
    
    if not preferences:
        preferences = NotificationPreference(user_id=str(user_id))
        session.add(preferences)
        session.commit()
    
    return preferences

def get_user_notifications(session, user_id, unread_only=False, limit=50):
    """Get notifications for a user"""
    query = session.query(WebNotification).filter_by(user_id=str(user_id))
    
    if unread_only:
        query = query.filter_by(is_read=False, is_dismissed=False)
    else:
        query = query.filter_by(is_dismissed=False)
    
    # Filter out expired notifications
    current_time = get_ist_now()
    query = query.filter(
        (WebNotification.expires_at.is_(None)) | 
        (WebNotification.expires_at > current_time)
    )
    
    return query.order_by(WebNotification.created_at.desc()).limit(limit).all()

def mark_notification_as_read(session, notification_id, user_id):
    """Mark a notification as read"""
    notification = session.query(WebNotification).filter_by(
        id=notification_id, user_id=str(user_id)
    ).first()
    
    if notification:
        notification.mark_as_read()
        session.commit()
        return True
    
    return False

def dismiss_notification(session, notification_id, user_id):
    """Dismiss a notification"""
    notification = session.query(WebNotification).filter_by(
        id=notification_id, user_id=str(user_id)
    ).first()
    
    if notification:
        notification.dismiss()
        session.commit()
        return True
    
    return False

def get_unread_notification_count(session, user_id):
    """Get count of unread notifications for a user"""
    current_time = get_ist_now()
    
    return session.query(WebNotification).filter_by(
        user_id=str(user_id),
        is_read=False,
        is_dismissed=False
    ).filter(
        (WebNotification.expires_at.is_(None)) | 
        (WebNotification.expires_at > current_time)
    ).count()

def cleanup_expired_notifications(session):
    """Clean up expired notifications"""
    current_time = get_ist_now()
    
    expired_notifications = session.query(WebNotification).filter(
        WebNotification.expires_at <= current_time
    ).all()
    
    for notification in expired_notifications:
        session.delete(notification)
    
    session.commit()
    return len(expired_notifications)

# Notification template functions for common scenarios
def notify_task_assigned(session, user_id, task_title, task_id):
    """Create notification for task assignment"""
    return create_web_notification(
        session=session,
        user_id=user_id,
        title=f"New Task Assigned: {task_title}",
        message=f"You have been assigned a new task: {task_title}. Click to view details.",
        notification_type='task',
        priority='high',
        icon='📋',
        color='blue',
        action_url=f'/tasks',
        action_text='View Task',
        related_id=task_id
    )

def notify_leave_status(session, user_id, leave_status, leave_id):
    """Create notification for leave status change"""
    status_colors = {
        'approved': 'green',
        'rejected': 'red',
        'pending': 'yellow'
    }
    
    status_icons = {
        'approved': '✅',
        'rejected': '❌',
        'pending': '⏳'
    }
    
    return create_web_notification(
        session=session,
        user_id=user_id,
        title=f"Leave Request {leave_status.title()}",
        message=f"Your leave request has been {leave_status}. Click to view details.",
        notification_type='leave',
        priority='high',
        icon=status_icons.get(leave_status, '📅'),
        color=status_colors.get(leave_status, 'blue'),
        action_url=f'/leaves',
        action_text='View Leave',
        related_id=leave_id
    )

def notify_reward_redeemed(session, user_id, reward_name, points_used):
    """Create notification for reward redemption"""
    return create_web_notification(
        session=session,
        user_id=user_id,
        title="Reward Redeemed!",
        message=f"You successfully redeemed '{reward_name}' for {points_used} points!",
        notification_type='reward',
        priority='normal',
        icon='🎁',
        color='purple',
        action_url='/rewards',
        action_text='View Rewards'
    )

def notify_social_activity(session, user_id, sender_name, activity_name):
    """Create notification for social activity received"""
    return create_web_notification(
        session=session,
        user_id=user_id,
        title=f"You received {activity_name}!",
        message=f"{sender_name} sent you {activity_name}. Spread the positivity!",
        notification_type='social',
        priority='normal',
        icon='🤗',
        color='green',
        action_url='/profile',
        action_text='View Profile'
    )

def notify_system_message(session, user_id, title, message, priority='normal'):
    """Create system notification"""
    return create_web_notification(
        session=session,
        user_id=user_id,
        title=title,
        message=message,
        notification_type='system',
        priority=priority,
        icon='🔔',
        color='blue'
    )

# NEW: Recruitment & Onboarding Models

class JobOpening(Base):
    """Model for job openings (external postings from LinkedIn, etc.)"""
    __tablename__ = 'job_openings'
    
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    department = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    requirements = Column(Text, nullable=True)
    location = Column(String(200), nullable=True)
    employment_type = Column(String(50), default='full_time')  # full_time, part_time, contract, internship
    experience_level = Column(String(50), nullable=True)  # entry, mid, senior, executive
    
    # External posting details
    external_platform = Column(String(100), nullable=True)  # linkedin, naukri, indeed, etc.
    external_url = Column(String(500), nullable=True)  # Link to external posting
    posted_date = Column(DateTime(timezone=True), nullable=True)  # When posted externally
    closing_date = Column(DateTime(timezone=True), nullable=True)
    
    # Internal tracking
    status = Column(String(50), default='active')  # active, closed, on_hold, filled
    created_by = Column(String(100), nullable=False)  # HR user who created the opening
    priority = Column(String(50), default='medium')  # low, medium, high, urgent
    
    # Hiring details
    positions_available = Column(Integer, default=1)
    positions_filled = Column(Integer, default=0)
    budget_min = Column(Float, nullable=True)
    budget_max = Column(Float, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    applications = relationship("JobApplication", back_populates="job_opening", cascade="all, delete-orphan")
    
    def get_created_by_name(self, session):
        """Get display name for creator"""
        return get_user_display_name(session, self.created_by)
    
    def get_application_count(self):
        """Get total number of applications"""
        return len(self.applications)
    
    def get_applications_by_status(self, status):
        """Get applications by status"""
        return [app for app in self.applications if app.status == status]
    
    def get_hired_count(self):
        """Get number of hired candidates"""
        return len([app for app in self.applications if app.status == 'hired'])

class JobApplication(Base):
    """Enhanced model for job applications with comprehensive applicant tracking"""
    __tablename__ = 'job_applications'
    
    id = Column(Integer, primary_key=True)
    job_opening_id = Column(Integer, ForeignKey('job_openings.id'), nullable=False)
    
    # Applicant Personal Information
    applicant_name = Column(String(200), nullable=False)
    applicant_email = Column(String(200), nullable=False)
    applicant_phone = Column(String(20), nullable=True)
    applicant_address = Column(Text, nullable=True)
    applicant_city = Column(String(100), nullable=True)
    applicant_state = Column(String(100), nullable=True)
    applicant_country = Column(String(100), nullable=True)
    
    # Professional Information
    current_company = Column(String(200), nullable=True)
    current_designation = Column(String(200), nullable=True)
    total_experience_years = Column(Integer, nullable=True)
    relevant_experience_years = Column(Integer, nullable=True)
    current_salary = Column(Float, nullable=True)
    expected_salary = Column(Float, nullable=True)
    notice_period_days = Column(Integer, nullable=True)
    
    # Documents and Portfolio
    resume_file_path = Column(String(500), nullable=True)
    cover_letter = Column(Text, nullable=True)
    portfolio_url = Column(String(500), nullable=True)
    linkedin_url = Column(String(500), nullable=True)
    github_url = Column(String(500), nullable=True)
    other_profile_urls = Column(Text, nullable=True)  # JSON string for multiple URLs
    
    # Application Tracking
    status = Column(String(50), default='applied')  # applied, screening, interview_scheduled, interviewed, offered, hired, rejected, withdrawn
    source = Column(String(100), nullable=True)  # linkedin, naukri, referral, website, etc.
    assigned_to = Column(String(100), nullable=True)  # HR person handling this application
    
    # Custom Tags and Notes
    tags = Column(Text, nullable=True)  # JSON array of tags like ['good_fit', 'immediate_joiner', 'overqualified']
    internal_notes = Column(Text, nullable=True)  # Private HR notes
    rejection_reason = Column(Text, nullable=True)
    
    # Interview Process
    interview_rounds_completed = Column(Integer, default=0)
    next_interview_scheduled = Column(DateTime(timezone=True), nullable=True)
    interview_feedback = Column(Text, nullable=True)  # JSON string for feedback from each round
    
    # Availability
    availability_date = Column(Date, nullable=True)
    preferred_interview_times = Column(Text, nullable=True)  # JSON string
    timezone = Column(String(50), nullable=True)
    
    # Skills and Education
    key_skills = Column(Text, nullable=True)  # JSON array of skills
    education_details = Column(Text, nullable=True)  # JSON string for education info
    certifications = Column(Text, nullable=True)  # JSON array of certifications
    
    # Communication History
    last_contacted = Column(DateTime(timezone=True), nullable=True)
    communication_log = Column(Text, nullable=True)  # JSON array of communication history
    
    # Timestamps
    applied_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    job_opening = relationship("JobOpening", back_populates="applications")
    reference_checks = relationship("ReferenceCheck", back_populates="application", cascade="all, delete-orphan")
    background_checks = relationship("BackgroundCheck", back_populates="application", cascade="all, delete-orphan")
    interviews = relationship("Interview", back_populates="application", cascade="all, delete-orphan")
    
    def get_assigned_to_name(self, session):
        """Get display name for assigned HR person"""
        if self.assigned_to:
            return get_user_display_name(session, self.assigned_to)
        return "Unassigned"
    
    def get_status_color(self):
        """Get color for application status"""
        colors = {
            'applied': 'blue',
            'screening': 'yellow',
            'interview_scheduled': 'purple',
            'interviewed': 'indigo',
            'offered': 'green',
            'hired': 'green',
            'rejected': 'red',
            'withdrawn': 'gray'
        }
        return colors.get(self.status, 'gray')
    
    def get_tags_list(self):
        """Get tags as a list"""
        if self.tags:
            try:
                import json
                return json.loads(self.tags)
            except:
                return []
        return []
    
    def add_tag(self, tag):
        """Add a tag to the application"""
        import json
        tags = self.get_tags_list()
        if tag not in tags:
            tags.append(tag)
            self.tags = json.dumps(tags)
    
    def remove_tag(self, tag):
        """Remove a tag from the application"""
        import json
        tags = self.get_tags_list()
        if tag in tags:
            tags.remove(tag)
            self.tags = json.dumps(tags)
    
    def get_skills_list(self):
        """Get skills as a list"""
        if self.key_skills:
            try:
                import json
                return json.loads(self.key_skills)
            except:
                return []
        return []

class Interview(Base):
    """Model for tracking interview rounds and scheduling"""
    __tablename__ = 'interviews'
    
    id = Column(Integer, primary_key=True)
    application_id = Column(Integer, ForeignKey('job_applications.id'), nullable=False)
    
    # Interview Details
    round_number = Column(Integer, nullable=False)  # 1, 2, 3, etc.
    interview_type = Column(String(50), nullable=False)  # phone, video, in_person, technical, hr, final
    title = Column(String(200), nullable=True)  # e.g., "Technical Round", "HR Discussion"
    
    # Scheduling
    scheduled_date = Column(DateTime(timezone=True), nullable=True)
    duration_minutes = Column(Integer, default=60)
    location = Column(String(200), nullable=True)  # Office address or meeting link
    meeting_link = Column(String(500), nullable=True)  # Video call link
    
    # Participants
    interviewer_ids = Column(Text, nullable=True)  # JSON array of Discord IDs
    interviewer_names = Column(Text, nullable=True)  # JSON array of names (for external interviewers)
    
    # Status and Results
    status = Column(String(50), default='scheduled')  # scheduled, completed, cancelled, rescheduled, no_show
    result = Column(String(50), nullable=True)  # pass, fail, on_hold, pending
    score = Column(Float, nullable=True)  # Interview score (0-10)
    
    # Feedback
    feedback = Column(Text, nullable=True)
    strengths = Column(Text, nullable=True)
    concerns = Column(Text, nullable=True)
    recommendation = Column(String(50), nullable=True)  # hire, reject, next_round, on_hold
    
    # Administrative
    conducted_by = Column(String(100), nullable=True)  # HR person who managed this interview
    notes = Column(Text, nullable=True)  # Administrative notes
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    application = relationship("JobApplication", back_populates="interviews")
    
    def get_conducted_by_name(self, session):
        """Get display name for HR person who conducted the interview"""
        if self.conducted_by:
            return get_user_display_name(session, self.conducted_by)
        return "Not assigned"
    
    def get_interviewer_names_list(self):
        """Get interviewer names as a list"""
        if self.interviewer_names:
            try:
                import json
                return json.loads(self.interviewer_names)
            except:
                return []
        return []
    
    def get_status_color(self):
        """Get color for interview status"""
        colors = {
            'scheduled': 'blue',
            'completed': 'green',
            'cancelled': 'red',
            'rescheduled': 'yellow',
            'no_show': 'red'
        }
        return colors.get(self.status, 'gray')

class ReferenceCheck(Base):
    """Model for reference checks"""
    __tablename__ = 'reference_checks'
    
    id = Column(Integer, primary_key=True)
    application_id = Column(Integer, ForeignKey('job_applications.id'), nullable=False)
    
    # Reference details
    reference_name = Column(String(200), nullable=False)
    reference_email = Column(String(200), nullable=True)
    reference_phone = Column(String(20), nullable=True)
    reference_designation = Column(String(200), nullable=True)
    reference_company = Column(String(200), nullable=True)
    relationship_type = Column(String(100), nullable=True)  # manager, colleague, client, etc.
    
    # Check details
    status = Column(String(50), default='pending')  # pending, contacted, completed, no_response
    conducted_by = Column(String(100), nullable=True)  # HR person who conducted the check
    feedback = Column(Text, nullable=True)
    rating = Column(Integer, nullable=True)  # 1-5 rating
    would_rehire = Column(Boolean, nullable=True)
    
    # Timestamps
    requested_at = Column(DateTime(timezone=True), default=get_ist_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    application = relationship("JobApplication", back_populates="reference_checks")
    
    def get_conducted_by_name(self, session):
        """Get display name for HR person who conducted the check"""
        if self.conducted_by:
            return get_user_display_name(session, self.conducted_by)
        return "Not assigned"

class BackgroundCheck(Base):
    """Model for background verification"""
    __tablename__ = 'background_checks'
    
    id = Column(Integer, primary_key=True)
    application_id = Column(Integer, ForeignKey('job_applications.id'), nullable=False)
    
    # Check details
    check_type = Column(String(100), nullable=False)  # education, employment, criminal, credit, etc.
    status = Column(String(50), default='pending')  # pending, in_progress, completed, failed
    vendor = Column(String(200), nullable=True)  # Third-party verification service
    
    # Results
    result = Column(String(50), nullable=True)  # clear, discrepancy, failed
    details = Column(Text, nullable=True)
    document_path = Column(String(500), nullable=True)  # Path to verification document
    
    # Process tracking
    initiated_by = Column(String(100), nullable=True)  # HR person who initiated
    cost = Column(Float, nullable=True)
    
    # Timestamps
    initiated_at = Column(DateTime(timezone=True), default=get_ist_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    application = relationship("JobApplication", back_populates="background_checks")
    
    def get_initiated_by_name(self, session):
        """Get display name for HR person who initiated the check"""
        if self.initiated_by:
            return get_user_display_name(session, self.initiated_by)
        return "Not assigned"

# NEW: Advanced Audit Trail Models

class SystemAuditLog(Base):
    """Enhanced audit trail for all system activities"""
    __tablename__ = 'system_audit_logs'
    
    id = Column(Integer, primary_key=True)
    
    # User information
    user_id = Column(String(100), nullable=True)  # Discord ID (nullable for system actions)
    user_name = Column(String(200), nullable=True)
    user_role = Column(String(50), nullable=True)
    user_email = Column(String(200), nullable=True)
    
    # Action details
    action_type = Column(String(100), nullable=False)  # create, update, delete, login, logout, view, etc.
    resource_type = Column(String(100), nullable=False)  # user, task, project, leave, etc.
    resource_id = Column(String(100), nullable=True)  # ID of the affected resource
    
    # Change details
    old_values = Column(Text, nullable=True)  # JSON string of old values
    new_values = Column(Text, nullable=True)  # JSON string of new values
    changes_summary = Column(Text, nullable=True)  # Human-readable summary of changes
    
    # Request details
    ip_address = Column(String(45), nullable=True)  # Support IPv6
    user_agent = Column(Text, nullable=True)
    request_method = Column(String(10), nullable=True)  # GET, POST, PUT, DELETE
    request_url = Column(String(500), nullable=True)
    session_id = Column(String(100), nullable=True)
    
    # Context
    platform = Column(String(50), nullable=True)  # web, discord, api
    success = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    timestamp = Column(DateTime(timezone=True), default=get_ist_now)
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_audit_user_id', 'user_id'),
        Index('idx_audit_timestamp', 'timestamp'),
        Index('idx_audit_action_type', 'action_type'),
        Index('idx_audit_resource_type', 'resource_type'),
        Index('idx_audit_ip_address', 'ip_address'),
        Index('idx_audit_user_timestamp', 'user_id', 'timestamp'),
    )
    
    def get_user_display_name(self, session):
        """Get display name for user"""
        if self.user_id:
            return get_user_display_name(session, self.user_id)
        return "System"
    
    def get_changes_dict(self):
        """Get changes as dictionary"""
        import json
        try:
            if self.old_values and self.new_values:
                return {
                    'old': json.loads(self.old_values),
                    'new': json.loads(self.new_values)
                }
        except:
            pass
        return None

class LoginLog(Base):
    """Detailed login tracking with IP and device information"""
    __tablename__ = 'login_logs'
    
    id = Column(Integer, primary_key=True)
    
    # User information
    user_id = Column(String(100), nullable=False)  # Discord ID
    user_email = Column(String(200), nullable=True)
    
    # Login details
    login_type = Column(String(50), nullable=False)  # web, discord, api
    success = Column(Boolean, nullable=False)
    failure_reason = Column(String(200), nullable=True)
    
    # Network information
    ip_address = Column(String(45), nullable=False)  # Support IPv6
    country = Column(String(100), nullable=True)
    city = Column(String(100), nullable=True)
    is_suspicious = Column(Boolean, default=False)  # Flagged as suspicious
    
    # Device information
    user_agent = Column(Text, nullable=True)
    device_type = Column(String(50), nullable=True)  # desktop, mobile, tablet
    browser = Column(String(100), nullable=True)
    operating_system = Column(String(100), nullable=True)
    
    # Session information
    session_id = Column(String(100), nullable=True)
    session_duration = Column(Integer, nullable=True)  # Duration in seconds
    
    # Security flags
    is_new_device = Column(Boolean, default=False)
    is_new_location = Column(Boolean, default=False)
    requires_2fa = Column(Boolean, default=False)
    
    # Timestamps
    login_time = Column(DateTime(timezone=True), default=get_ist_now)
    logout_time = Column(DateTime(timezone=True), nullable=True)
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_login_user_id', 'user_id'),
        Index('idx_login_time', 'login_time'),
        Index('idx_login_ip', 'ip_address'),
        Index('idx_login_suspicious', 'is_suspicious'),
        Index('idx_login_user_time', 'user_id', 'login_time'),
    )
    
    def get_user_display_name(self, session):
        """Get display name for user"""
        return get_user_display_name(session, self.user_id)
    
    def get_location_string(self):
        """Get formatted location string"""
        if self.city and self.country:
            return f"{self.city}, {self.country}"
        elif self.country:
            return self.country
        return "Unknown"
    
    def get_device_string(self):
        """Get formatted device string"""
        parts = []
        if self.browser:
            parts.append(self.browser)
        if self.operating_system:
            parts.append(self.operating_system)
        return " on ".join(parts) if parts else "Unknown Device"

# Helper functions for new models

def create_audit_log(session, user_id, action_type, resource_type, resource_id=None, 
                    old_values=None, new_values=None, changes_summary=None,
                    ip_address=None, user_agent=None, request_method=None, 
                    request_url=None, platform='web', success=True, error_message=None):
    """Create an audit log entry"""
    try:
        import json
        
        # Get user details
        user = None
        if user_id:
            user = get_user_by_discord_id(session, user_id)
        
        audit_log = SystemAuditLog(
            user_id=str(user_id) if user_id else None,
            user_name=user.name if user else None,
            user_role=user.role if user else None,
            user_email=user.email if user else None,
            action_type=action_type,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            old_values=json.dumps(old_values) if old_values else None,
            new_values=json.dumps(new_values) if new_values else None,
            changes_summary=changes_summary,
            ip_address=ip_address,
            user_agent=user_agent,
            request_method=request_method,
            request_url=request_url,
            platform=platform,
            success=success,
            error_message=error_message
        )
        
        session.add(audit_log)
        session.commit()
        
        logger.info(f"Created audit log: {action_type} on {resource_type} by {user_id}")
        return audit_log
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error creating audit log: {e}")
        return None

def create_login_log(session, user_id, login_type='web', success=True, ip_address=None,
                    user_agent=None, failure_reason=None, session_id=None):
    """Create a login log entry"""
    try:
        user = get_user_by_discord_id(session, user_id) if user_id else None
        
        # Parse user agent for device info (simplified)
        device_type = 'desktop'
        browser = 'Unknown'
        operating_system = 'Unknown'
        
        if user_agent:
            user_agent_lower = user_agent.lower()
            if 'mobile' in user_agent_lower or 'android' in user_agent_lower or 'iphone' in user_agent_lower:
                device_type = 'mobile'
            elif 'tablet' in user_agent_lower or 'ipad' in user_agent_lower:
                device_type = 'tablet'
            
            if 'chrome' in user_agent_lower:
                browser = 'Chrome'
            elif 'firefox' in user_agent_lower:
                browser = 'Firefox'
            elif 'safari' in user_agent_lower:
                browser = 'Safari'
            elif 'edge' in user_agent_lower:
                browser = 'Edge'
            
            if 'windows' in user_agent_lower:
                operating_system = 'Windows'
            elif 'mac' in user_agent_lower:
                operating_system = 'macOS'
            elif 'linux' in user_agent_lower:
                operating_system = 'Linux'
            elif 'android' in user_agent_lower:
                operating_system = 'Android'
            elif 'ios' in user_agent_lower:
                operating_system = 'iOS'
        
        # Check for suspicious activity (simplified)
        is_suspicious = False
        is_new_device = False
        is_new_location = False
        
        if success and user_id and ip_address:
            # Check if this is a new IP for the user
            recent_logins = session.query(LoginLog).filter(
                LoginLog.user_id == str(user_id),
                LoginLog.success == True,
                LoginLog.ip_address != ip_address
            ).limit(10).all()
            
            if len(recent_logins) > 0:
                is_new_location = True
                # Simple heuristic: if all recent logins are from different IPs, mark as suspicious
                if len(set(log.ip_address for log in recent_logins)) > 3:
                    is_suspicious = True
        
        login_log = LoginLog(
            user_id=str(user_id) if user_id else None,
            user_email=user.email if user else None,
            login_type=login_type,
            success=success,
            failure_reason=failure_reason,
            ip_address=ip_address,
            user_agent=user_agent,
            device_type=device_type,
            browser=browser,
            operating_system=operating_system,
            session_id=session_id,
            is_suspicious=is_suspicious,
            is_new_device=is_new_device,
            is_new_location=is_new_location
        )
        
        session.add(login_log)
        session.commit()
        
        logger.info(f"Created login log for user {user_id}: {success}")
        return login_log
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error creating login log: {e}")
        return None

def should_log_audit_event(action_type, resource_type, request_method=None):
    """
    Smart filter to determine if an event should be audited
    Returns True if the event should be logged, False otherwise
    """
    
    # NEVER log these actions (routine operations that would bloat the database)
    NEVER_LOG = [
        ('view', 'audit_logs'),      # Don't log viewing audit logs (infinite loop)
        ('view', 'dashboard'),       # Don't log dashboard views
        ('view', 'notifications'),   # Don't log notification views
        ('view', 'profile'),         # Don't log profile views
        ('view', 'settings'),        # Don't log settings views
    ]
    
    # ALWAYS log these critical actions (security and compliance)
    ALWAYS_LOG = [
        'login', 'logout',           # Authentication events
        'create', 'delete',          # Resource creation/deletion
        'approve', 'reject',         # Approval workflows
        'assign', 'unassign',        # Assignment changes
        'escalate',                  # Escalations
        'export',                    # Data exports
        'import',                    # Data imports
        'change_role',               # Role changes
        'change_status',             # Status changes
        'password_reset',            # Password operations
        'data_breach',               # Security incidents
        'system_config',             # System configuration changes
    ]
    
    # CONDITIONALLY log based on resource type
    IMPORTANT_RESOURCES = [
        'user', 'employee',          # User management
        'payroll', 'salary_slip',    # Financial data
        'leave_request',             # Leave management
        'project', 'task',           # Work items
        'job_application',           # Recruitment
        'job_opening',               # Recruitment
        'interview_feedback',        # Recruitment
        'reward',                    # Rewards system
        'social_activity',           # Social interactions (high-value only)
    ]
    
    # Check never log first
    for never_action, never_resource in NEVER_LOG:
        if action_type == never_action and resource_type == never_resource:
            return False
    
    # Always log critical actions
    if action_type in ALWAYS_LOG:
        return True
    
    # Log updates only for important resources
    if action_type == 'update' and resource_type in IMPORTANT_RESOURCES:
        return True
    
    # Log views only for sensitive resources (not routine pages)
    if action_type == 'view':
        SENSITIVE_VIEWS = ['employee', 'payroll', 'salary_slip', 'audit_logs', 'system_config']
        if resource_type in SENSITIVE_VIEWS:
            return True
        else:
            return False
    
    # Log all POST/PUT/DELETE requests (data modifications)
    if request_method in ['POST', 'PUT', 'DELETE', 'PATCH']:
        return True
    
    # Don't log routine GET requests by default
    return False

def create_smart_audit_log(session, user_id, action_type, resource_type, resource_id=None, 
                          old_values=None, new_values=None, changes_summary=None,
                          ip_address=None, user_agent=None, request_method=None, 
                          request_url=None, platform='web', success=True, error_message=None):
    """
    Smart audit logging that only logs important events to prevent database bloat
    """
    
    # Check if this event should be logged
    if not should_log_audit_event(action_type, resource_type, request_method):
        return None
    
    # If we should log it, use the regular audit log function
    return create_audit_log(
        session=session,
        user_id=user_id,
        action_type=action_type,
        resource_type=resource_type,
        resource_id=resource_id,
        old_values=old_values,
        new_values=new_values,
        changes_summary=changes_summary,
        ip_address=ip_address,
        user_agent=user_agent,
        request_method=request_method,
        request_url=request_url,
        platform=platform,
        success=success,
        error_message=error_message
    )

def cleanup_old_audit_logs(session, days_to_keep=90):
    """
    Clean up old audit logs to prevent database bloat
    Keeps important logs longer, removes routine logs sooner
    """
    try:
        from datetime import datetime, timedelta
        
        cutoff_date = datetime.now() - timedelta(days=days_to_keep)
        
        # Define which logs to keep longer (important for compliance)
        KEEP_LONGER_ACTIONS = [
            'login', 'logout',           # Authentication - keep for compliance
            'create', 'delete',          # Data creation/deletion - keep for audit
            'approve', 'reject',         # Approval workflows - keep for compliance
            'change_role',               # Role changes - keep for security
            'export',                    # Data exports - keep for security
            'password_reset',            # Password operations - keep for security
        ]
        
        KEEP_LONGER_RESOURCES = [
            'user', 'employee',          # User management - keep for HR compliance
            'payroll', 'salary_slip',    # Financial - keep for accounting compliance
            'leave_request',             # Leave management - keep for HR compliance
        ]
        
        # Delete routine logs older than cutoff date
        routine_logs_deleted = session.query(SystemAuditLog).filter(
            SystemAuditLog.timestamp < cutoff_date,
            ~SystemAuditLog.action_type.in_(KEEP_LONGER_ACTIONS),
            ~SystemAuditLog.resource_type.in_(KEEP_LONGER_RESOURCES)
        ).delete(synchronize_session=False)
        
        # Delete very old logs (even important ones) after 2 years
        very_old_cutoff = datetime.now() - timedelta(days=730)
        old_logs_deleted = session.query(SystemAuditLog).filter(
            SystemAuditLog.timestamp < very_old_cutoff
        ).delete(synchronize_session=False)
        
        # Delete old login logs (keep only 6 months for performance)
        login_cutoff = datetime.now() - timedelta(days=180)
        old_logins_deleted = session.query(LoginLog).filter(
            LoginLog.login_time < login_cutoff
        ).delete(synchronize_session=False)
        
        session.commit()
        
        total_deleted = routine_logs_deleted + old_logs_deleted + old_logins_deleted
        logger.info(f"Cleanup completed: {routine_logs_deleted} routine logs, {old_logs_deleted} very old logs, {old_logins_deleted} old login logs deleted")
        
        return {
            'routine_logs_deleted': routine_logs_deleted,
            'old_logs_deleted': old_logs_deleted,
            'old_logins_deleted': old_logins_deleted,
            'total_deleted': total_deleted
        }
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error during audit log cleanup: {e}")
        return None

def get_audit_log_stats(session):
    """Get comprehensive audit log statistics"""
    try:
        # Total logs count
        total_logs = session.query(SystemAuditLog).count()
        
        # Logs by action type
        action_stats = session.query(
            SystemAuditLog.action_type,
            func.count(SystemAuditLog.id).label('count')
        ).group_by(SystemAuditLog.action_type).all()
        
        # Logs by resource type
        resource_stats = session.query(
            SystemAuditLog.resource_type,
            func.count(SystemAuditLog.id).label('count')
        ).group_by(SystemAuditLog.resource_type).all()
        
        # Logs by platform
        platform_stats = session.query(
            SystemAuditLog.platform,
            func.count(SystemAuditLog.id).label('count')
        ).group_by(SystemAuditLog.platform).all()
        
        # Recent activity (last 24 hours)
        from datetime import datetime, timedelta
        yesterday = datetime.utcnow() - timedelta(days=1)
        recent_activity = session.query(SystemAuditLog).filter(
            SystemAuditLog.timestamp >= yesterday
        ).count()
        
        # Failed operations
        failed_operations = session.query(SystemAuditLog).filter(
            SystemAuditLog.success == False
        ).count()
        
        # Most active users (top 10)
        active_users = session.query(
            SystemAuditLog.user_name,
            func.count(SystemAuditLog.id).label('activity_count')
        ).filter(
            SystemAuditLog.user_name.isnot(None)
        ).group_by(SystemAuditLog.user_name).order_by(
            func.count(SystemAuditLog.id).desc()
        ).limit(10).all()
        
        return {
            'total_logs': total_logs,
            'recent_activity_24h': recent_activity,
            'failed_operations': failed_operations,
            'action_breakdown': {action: count for action, count in action_stats},
            'resource_breakdown': {resource: count for resource, count in resource_stats},
            'platform_breakdown': {platform: count for platform, count in platform_stats},
            'most_active_users': [
                {'name': name, 'activity_count': count} 
                for name, count in active_users
            ]
        }
        
    except Exception as e:
        logger.error(f"Error getting audit log stats: {e}")
        return {
            'total_logs': 0,
            'recent_activity_24h': 0,
            'failed_operations': 0,
            'action_breakdown': {},
            'resource_breakdown': {},
            'platform_breakdown': {},
            'most_active_users': []
        }

def export_employees_to_csv(session, include_inactive=False, department_filter=None):
    """
    Export employee data to CSV format
    
    Args:
        session: Database session
        include_inactive: Whether to include inactive employees
        department_filter: Filter by specific department
    
    Returns:
        tuple: (csv_data, filename)
    """
    import csv
    import io
    from datetime import datetime
    
    try:
        # Build query
        query = session.query(User)
        
        if not include_inactive:
            query = query.filter(User.is_active == True)
        
        if department_filter:
            query = query.filter(User.department == department_filter)
        
        # Order by employee ID, then by name
        query = query.order_by(User.employee_id.asc().nullslast(), User.name.asc())
        
        employees = query.all()
        
        if not employees:
            return None, None
        
        # Create CSV in memory
        output = io.StringIO()
        
        # Get CSV headers from the first employee
        csv_dict = employees[0].to_csv_dict()
        fieldnames = list(csv_dict.keys())
        
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        
        # Write employee data
        for employee in employees:
            writer.writerow(employee.to_csv_dict())
        
        # Generate filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        department_suffix = f"_{department_filter}" if department_filter else ""
        status_suffix = "_all" if include_inactive else "_active"
        filename = f"employees_export{department_suffix}{status_suffix}_{timestamp}.csv"
        
        csv_data = output.getvalue()
        output.close()
        
        return csv_data, filename
        
    except Exception as e:
        logger.error(f"Error exporting employees to CSV: {e}")
        return None, None

def get_employee_statistics(session):
    """
    Get comprehensive employee statistics for dashboard
    
    Returns:
        dict: Employee statistics
    """
    try:
        # Basic counts
        total_employees = session.query(User).count()
        active_employees = session.query(User).filter(User.is_active == True).count()
        inactive_employees = total_employees - active_employees
        
        # Department breakdown
        dept_stats = session.query(
            User.department,
            func.count(User.id).label('count')
        ).filter(
            User.is_active == True,
            User.department.isnot(None)
        ).group_by(User.department).all()
        
        # Employee type breakdown
        type_stats = session.query(
            User.employee_type,
            func.count(User.id).label('count')
        ).filter(
            User.is_active == True
        ).group_by(User.employee_type).all()
        
        # Profile completion stats
        completion_stats = session.query(
            func.avg(User.profile_completion_percentage).label('avg_completion'),
            func.min(User.profile_completion_percentage).label('min_completion'),
            func.max(User.profile_completion_percentage).label('max_completion')
        ).filter(User.is_active == True).first()
        
        # Recent hires (last 30 days)
        from datetime import datetime, timedelta
        thirty_days_ago = datetime.now().date() - timedelta(days=30)
        recent_hires = session.query(User).filter(
            User.is_active == True,
            User.join_date >= thirty_days_ago
        ).count()
        
        # Upcoming birthdays (next 30 days)
        today = datetime.now().date()
        next_month = today + timedelta(days=30)
        
        # Handle year-end wrap around for birthdays
        if today.month == 12 and next_month.month == 1:
            upcoming_birthdays = session.query(User).filter(
                User.is_active == True,
                User.birth_date.isnot(None),
                or_(
                    and_(
                        func.extract('month', User.birth_date) == today.month,
                        func.extract('day', User.birth_date) >= today.day
                    ),
                    func.extract('month', User.birth_date) == next_month.month
                )
            ).count()
        else:
            upcoming_birthdays = session.query(User).filter(
                User.is_active == True,
                User.birth_date.isnot(None),
                or_(
                    and_(
                        func.extract('month', User.birth_date) == today.month,
                        func.extract('day', User.birth_date) >= today.day
                    ),
                    and_(
                        func.extract('month', User.birth_date) == next_month.month,
                        func.extract('day', User.birth_date) <= next_month.day
                    )
                )
            ).count()
        
        return {
            'total_employees': total_employees,
            'active_employees': active_employees,
            'inactive_employees': inactive_employees,
            'recent_hires': recent_hires,
            'upcoming_birthdays': upcoming_birthdays,
            'department_breakdown': {dept or 'Unassigned': count for dept, count in dept_stats},
            'employee_type_breakdown': {emp_type or 'full_time': count for emp_type, count in type_stats},
            'profile_completion': {
                'average': round(completion_stats.avg_completion or 0, 1),
                'minimum': completion_stats.min_completion or 0,
                'maximum': completion_stats.max_completion or 0
            }
        }
        
    except Exception as e:
        logger.error(f"Error getting employee statistics: {e}")
        return {
            'total_employees': 0,
            'active_employees': 0,
            'inactive_employees': 0,
            'recent_hires': 0,
            'upcoming_birthdays': 0,
            'department_breakdown': {},
            'employee_type_breakdown': {},
            'profile_completion': {'average': 0, 'minimum': 0, 'maximum': 0}
        }

def initialize_default_departments(session):
    """Initialize default departments if they don't exist"""
    try:
        # Check if departments already exist
        existing_count = session.query(Department).count()
        if existing_count > 0:
            logger.info(f"Departments already exist ({existing_count} found). Skipping initialization.")
            return
        
        # Default departments with descriptions and colors
        default_departments = [
            {
                'name': 'IT',
                'description': 'Information Technology - Software development, system administration, and technical support',
                'color': '#0066cc'
            },
            {
                'name': 'HR',
                'description': 'Human Resources - Recruitment, employee relations, and organizational development',
                'color': '#28a745'
            },
            {
                'name': 'Finance',
                'description': 'Finance and Accounting - Financial planning, budgeting, and accounting operations',
                'color': '#ffc107'
            },
            {
                'name': 'Marketing',
                'description': 'Marketing and Communications - Brand management, digital marketing, and customer engagement',
                'color': '#e83e8c'
            },
            {
                'name': 'Sales',
                'description': 'Sales and Business Development - Client acquisition, account management, and revenue generation',
                'color': '#fd7e14'
            },
            {
                'name': 'Operations',
                'description': 'Operations and Project Management - Process optimization and operational excellence',
                'color': '#6610f2'
            },
            {
                'name': 'Support',
                'description': 'Customer Support - Technical support, customer service, and issue resolution',
                'color': '#17a2b8'
            },
            {
                'name': 'Management',
                'description': 'Executive Management - Strategic planning, leadership, and organizational oversight',
                'color': '#dc3545'
            }
        ]
        
        # Create departments
        for dept_data in default_departments:
            department = Department(
                name=dept_data['name'],
                description=dept_data['description'],
                color=dept_data['color'],
                is_active=True
            )
            session.add(department)
        
        session.commit()
        logger.info(f"Successfully initialized {len(default_departments)} default departments")
        
    except Exception as e:
        logger.error(f"Error initializing default departments: {e}")
        session.rollback()

def get_active_departments(session):
    """Get all active departments"""
    try:
        return session.query(Department).filter(Department.is_active == True).order_by(Department.name).all()
    except Exception as e:
        logger.error(f"Error fetching active departments: {e}")
        return []

def get_department_names(session):
    """Get list of active department names"""
    try:
        departments = session.query(Department.name).filter(Department.is_active == True).order_by(Department.name).all()
        return [dept.name for dept in departments]
    except Exception as e:
        logger.error(f"Error fetching department names: {e}")
        return []

# WFH Request Helper Functions
def can_user_checkin_checkout(session, user_id):
    """Check if user can check-in/checkout based on role and WFH permissions"""
    user = session.query(User).filter_by(discord_id=user_id).first()
    if not user:
        return False
    
    # HR, Admin, Management can always use manual entry
    if user.role in ['admin', 'hr', 'management']:
        return True
    
    # Check if user has WFH permissions
    if user.wfh_allowed:
        # If expiry date is set, validate it safely
        if user.wfh_valid_until:
            now_utc = datetime.now(timezone.utc)

            # If DB datetime is naive, assume UTC
            valid_until = user.wfh_valid_until
            if valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)

            return now_utc <= valid_until

        return True
    
    return False

def create_wfh_request(session, user_id, reason, request_type='temporary', start_date=None, end_date=None):
    """Create a new WFH request"""
    wfh_request = WFHRequest(
        user_id=user_id,
        reason=reason,
        request_type=request_type,
        start_date=start_date,
        end_date=end_date
    )
    session.add(wfh_request)
    session.commit()
    return wfh_request

def approve_wfh_request(session, request_id, approved_by):
    """Approve a WFH request and update user's WFH status"""
    wfh_request = session.query(WFHRequest).filter_by(id=request_id).first()
    if not wfh_request:
        return False
    
    # Update request status
    wfh_request.status = 'approved'
    wfh_request.approved_by = approved_by
    wfh_request.approved_at = get_ist_now()
    
    # Update user's WFH permissions
    user = session.query(User).filter_by(discord_id=wfh_request.user_id).first()
    if user:
        user.wfh_allowed = True
        user.wfh_reason = wfh_request.reason
        user.wfh_approved_by = approved_by
        user.wfh_approved_at = get_ist_now()
        
        # Set expiry date for temporary requests
        if wfh_request.request_type == 'temporary' and wfh_request.end_date:
            from datetime import datetime, time
            from utils.timezone import IST
            # Create timezone-aware datetime for the end of the day
            naive_datetime = datetime.combine(wfh_request.end_date, time.max)
            user.wfh_valid_until = IST.localize(naive_datetime)
        else:
            user.wfh_valid_until = None
    
    session.commit()
    return True

def reject_wfh_request(session, request_id, rejected_by, rejection_reason):
    """Reject a WFH request"""
    wfh_request = session.query(WFHRequest).filter_by(id=request_id).first()
    if not wfh_request:
        return False
    
    wfh_request.status = 'rejected'
    wfh_request.approved_by = rejected_by
    wfh_request.rejection_reason = rejection_reason
    wfh_request.approved_at = get_ist_now()
    
    session.commit()
    return True

def revoke_wfh_permission(session, user_id, revoked_by):
    """Revoke WFH permission for a user"""
    user = session.query(User).filter_by(discord_id=user_id).first()
    if not user:
        return False
    
    user.wfh_allowed = False
    user.wfh_reason = None
    user.wfh_approved_by = None
    user.wfh_approved_at = None
    user.wfh_valid_until = None
    
    session.commit()
    return True

# NEW: Bug Reporting Models

class BugReport(Base):
    """Model for bug reports submitted by testers"""
    __tablename__ = 'bug_reports'
    
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    steps_to_reproduce = Column(Text, nullable=True)
    expected_behavior = Column(Text, nullable=True)
    actual_behavior = Column(Text, nullable=True)
    
    # Classification
    severity = Column(String(50), default='medium')  # low, medium, high, critical
    priority = Column(String(50), default='medium')  # low, medium, high, urgent
    bug_type = Column(String(100), default='functional')  # functional, ui, performance, security, etc.
    category = Column(String(100), nullable=True)  # web_app, discord_bot, api, database, etc.
    
    # Environment details
    browser = Column(String(100), nullable=True)
    operating_system = Column(String(100), nullable=True)
    device_type = Column(String(50), nullable=True)  # desktop, mobile, tablet
    screen_resolution = Column(String(50), nullable=True)
    
    # Status and assignment
    status = Column(String(50), default='new')  # new, assigned, in_progress, testing, closed, rejected
    assigned_to = Column(String(100), nullable=True)  # Discord User ID of assigned developer
    reported_by = Column(String(100), nullable=False)  # Discord User ID of tester
    
    # Metadata
    reproduced_by = Column(String(100), nullable=True)  # Who confirmed the bug
    closed_by = Column(String(100), nullable=True)  # Who closed the bug
    duplicate_of = Column(Integer, ForeignKey('bug_reports.id'), nullable=True)  # If bug is duplicate
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    comments = relationship("BugComment", back_populates="bug_report", cascade="all, delete-orphan")
    attachments = relationship("BugAttachment", back_populates="bug_report", cascade="all, delete-orphan")
    duplicates = relationship("BugReport", backref="original_bug", remote_side=[id])
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_bug_status', 'status'),
        Index('idx_bug_assigned_to', 'assigned_to'),
        Index('idx_bug_reported_by', 'reported_by'),
        Index('idx_bug_severity', 'severity'),
        Index('idx_bug_priority', 'priority'),
        Index('idx_bug_created_at', 'created_at'),
        Index('idx_bug_category', 'category'),
        Index('idx_bug_status_assigned', 'status', 'assigned_to'),  # Composite index
    )
    
    def get_reported_by_name(self, session):
        """Get display name for bug reporter"""
        return get_user_display_name(session, self.reported_by)
    
    def get_assigned_to_name(self, session):
        """Get display name for assigned developer"""
        if self.assigned_to:
            # Handle role-based assignments
            if self.assigned_to in ['developer', 'tester', 'designer', 'content_writer']:
                return f"{self.assigned_to.title()} Team"
            # Handle individual user assignments
            return get_user_display_name(session, self.assigned_to)
        return None
    
    def get_closed_by_name(self, session):
        """Get display name for who closed the bug"""
        if self.closed_by:
            return get_user_display_name(session, self.closed_by)
        return None
    
    def get_severity_color(self):
        """Get color for severity level"""
        colors = {
            'low': 'green',
            'medium': 'yellow',
            'high': 'orange',
            'critical': 'red'
        }
        return colors.get(self.severity, 'gray')
    
    def get_priority_color(self):
        """Get color for priority level"""
        colors = {
            'low': 'blue',
            'medium': 'yellow',
            'high': 'orange',
            'urgent': 'red'
        }
        return colors.get(self.priority, 'gray')
    
    def get_status_color(self):
        """Get color for status"""
        colors = {
            'new': 'blue',
            'assigned': 'yellow',
            'in_progress': 'orange',
            'testing': 'purple',
            'closed': 'green',
            'rejected': 'red'
        }
        return colors.get(self.status, 'gray')
    
    def get_age_days(self):
        """Get age of bug report in days"""
        from utils.timezone import convert_to_ist
        
        # Ensure both datetimes are timezone-aware for proper comparison
        now = get_ist_now()
        created_at = self.created_at
        
        # If created_at is timezone-naive, convert it to IST
        if created_at.tzinfo is None:
            import pytz
            created_at = pytz.timezone('Asia/Kolkata').localize(created_at)
        else:
            # If it's already timezone-aware, convert to IST
            created_at = convert_to_ist(created_at)
        
        return (now - created_at).days
    
    def is_overdue(self):
        """Check if bug is overdue based on priority"""
        days_old = self.get_age_days()
        if self.priority == 'urgent':
            return days_old > 1
        elif self.priority == 'high':
            return days_old > 3
        elif self.priority == 'medium':
            return days_old > 7
        else:  # low
            return days_old > 14
    
    def get_summary_dict(self):
        """Get bug summary for API responses"""
        return {
            'id': self.id,
            'title': self.title,
            'status': self.status,
            'severity': self.severity,
            'priority': self.priority,
            'category': self.category,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            'age_days': self.get_age_days(),
            'is_overdue': self.is_overdue()
        }

class BugComment(Base):
    """Model for comments on bug reports"""
    __tablename__ = 'bug_comments'
    
    id = Column(Integer, primary_key=True)
    bug_report_id = Column(Integer, ForeignKey('bug_reports.id'), nullable=False)
    user_id = Column(String(100), nullable=False)  # Discord User ID
    comment = Column(Text, nullable=False)
    comment_type = Column(String(50), default='comment')  # comment, status_change, assignment, resolution
    
    # For status changes and assignments
    old_value = Column(String(200), nullable=True)
    new_value = Column(String(200), nullable=True)
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Relationships
    bug_report = relationship("BugReport", back_populates="comments")
    
    def get_user_name(self, session):
        """Get display name for comment author"""
        return get_user_display_name(session, self.user_id)
    
    def is_system_comment(self):
        """Check if this is a system-generated comment"""
        return self.comment_type != 'comment'

class BugAttachment(Base):
    """Model for file attachments on bug reports"""
    __tablename__ = 'bug_attachments'
    
    id = Column(Integer, primary_key=True)
    bug_report_id = Column(Integer, ForeignKey('bug_reports.id'), nullable=False)
    filename = Column(String(200), nullable=False)
    original_filename = Column(String(200), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=True)  # Size in bytes
    mime_type = Column(String(100), nullable=True)
    uploaded_by = Column(String(100), nullable=False)  # Discord User ID
    
    # Timestamps
    uploaded_at = Column(DateTime(timezone=True), default=get_ist_now)
    
    # Relationships
    bug_report = relationship("BugReport", back_populates="attachments")
    
    def get_uploaded_by_name(self, session):
        """Get display name for uploader"""
        return get_user_display_name(session, self.uploaded_by)
    
    def get_file_size_formatted(self):
        """Get formatted file size"""
        if not self.file_size:
            return "Unknown"
        
        if self.file_size < 1024:
            return f"{self.file_size} B"
        elif self.file_size < 1024 * 1024:
            return f"{self.file_size / 1024:.1f} KB"
        else:
            return f"{self.file_size / (1024 * 1024):.1f} MB"
    
    def is_image(self):
        """Check if attachment is an image"""
        if self.mime_type:
            return self.mime_type.startswith('image/')
        return self.filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))

# NEW: Bug Reporting Helper Functions

def create_bug_report(session, title, description, reported_by, severity='medium', priority='medium', 
                     bug_type='functional', category=None, steps_to_reproduce=None, expected_behavior=None, 
                     actual_behavior=None, browser=None, operating_system=None, device_type=None, 
                     screen_resolution=None):
    """Create a new bug report"""
    try:
        bug = BugReport(
            title=title,
            description=description,
            reported_by=reported_by,
            severity=severity,
            priority=priority,
            bug_type=bug_type,
            category=category,
            steps_to_reproduce=steps_to_reproduce,
            expected_behavior=expected_behavior,
            actual_behavior=actual_behavior,
            browser=browser,
            operating_system=operating_system,
            device_type=device_type,
            screen_resolution=screen_resolution
        )
        
        session.add(bug)
        session.commit()
        
        # Create initial comment for bug creation
        create_bug_comment(session, bug.id, reported_by, f"Bug reported by {get_user_display_name(session, reported_by)}", 'status_change', '', 'new')
        
        logger.info(f"Bug report created: {title} by {reported_by}")
        return bug
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error creating bug report: {str(e)}")
        return None

def create_bug_comment(session, bug_report_id, user_id, comment, comment_type='comment', old_value=None, new_value=None):
    """Add a comment to a bug report"""
    try:
        bug_comment = BugComment(
            bug_report_id=bug_report_id,
            user_id=user_id,
            comment=comment,
            comment_type=comment_type,
            old_value=old_value,
            new_value=new_value
        )
        
        session.add(bug_comment)
        session.commit()
        
        return bug_comment
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error creating bug comment: {str(e)}")
        return None

def update_bug_status(session, bug_id, new_status, user_id, comment=None):
    """Update bug status and create a status change comment"""
    try:
        bug = session.get(BugReport, bug_id)
        if not bug:
            return False
        
        old_status = bug.status
        bug.status = new_status
        bug.updated_at = get_ist_now()
        
        # Set timestamps for specific status changes
        if new_status == 'assigned' and old_status != 'assigned':
            bug.assigned_at = get_ist_now()
        elif new_status == 'closed':
            bug.closed_at = get_ist_now()
            bug.closed_by = user_id
        
        session.commit()
        
        # Create status change comment
        status_comment = comment or f"Status changed from '{old_status}' to '{new_status}'"
        create_bug_comment(session, bug_id, user_id, status_comment, 'status_change', old_status, new_status)
        
        logger.info(f"Bug {bug_id} status changed from {old_status} to {new_status} by {user_id}")
        return True
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error updating bug status: {str(e)}")
        return False

def assign_bug(session, bug_id, assigned_to, assigned_by, comment=None):
    """Assign a bug to a developer"""
    try:
        bug = session.get(BugReport, bug_id)
        if not bug:
            return False
        
        old_assignee = bug.assigned_to
        bug.assigned_to = assigned_to
        bug.updated_at = get_ist_now()
        
        # If assigning for the first time or reassigning, update status
        if bug.status == 'new':
            bug.status = 'assigned'
            bug.assigned_at = get_ist_now()
        
        session.commit()
        
        # Create assignment comment
        if old_assignee:
            assignment_comment = comment or f"Bug reassigned from {get_user_display_name(session, old_assignee)} to {get_user_display_name(session, assigned_to)}"
        else:
            assignment_comment = comment or f"Bug assigned to {get_user_display_name(session, assigned_to)}"
        
        create_bug_comment(session, bug_id, assigned_by, assignment_comment, 'assignment', old_assignee, assigned_to)
        
        # Send Discord and web notifications for the assignment
        notify_bug_assignment(session, bug_id, assigned_to)
        
        logger.info(f"Bug {bug_id} assigned to {assigned_to} by {assigned_by}")
        return True
        
    except Exception as e:
        session.rollback()
        logger.error(f"Error assigning bug: {str(e)}")
        return False

def get_bug_statistics(session):
    """Get bug reporting statistics"""
    try:
        total_bugs = session.query(BugReport).count()
        
        # Bugs by status
        status_stats = {}
        statuses = session.query(BugReport.status, func.count(BugReport.id)).group_by(BugReport.status).all()
        for status, count in statuses:
            status_stats[status] = count
        
        # Bugs by severity
        severity_stats = {}
        severities = session.query(BugReport.severity, func.count(BugReport.id)).group_by(BugReport.severity).all()
        for severity, count in severities:
            severity_stats[severity] = count
        
        # Bugs by priority
        priority_stats = {}
        priorities = session.query(BugReport.priority, func.count(BugReport.id)).group_by(BugReport.priority).all()
        for priority, count in priorities:
            priority_stats[priority] = count
        
        # Recent bugs (last 7 days)
        week_ago = get_ist_now() - timedelta(days=7)
        recent_bugs = session.query(BugReport).filter(BugReport.created_at >= week_ago).count()
        
        # Overdue bugs
        overdue_bugs = session.query(BugReport).filter(
            BugReport.status.in_(['new', 'assigned', 'in_progress']),
            or_(
                and_(BugReport.priority == 'urgent', BugReport.created_at < get_ist_now() - timedelta(days=1)),
                and_(BugReport.priority == 'high', BugReport.created_at < get_ist_now() - timedelta(days=3)),
                and_(BugReport.priority == 'medium', BugReport.created_at < get_ist_now() - timedelta(days=7)),
                and_(BugReport.priority == 'low', BugReport.created_at < get_ist_now() - timedelta(days=14))
            )
        ).count()
        
        return {
            'total_bugs': total_bugs,
            'by_status': status_stats,
            'by_severity': severity_stats,
            'by_priority': priority_stats,
            'recent_bugs': recent_bugs,
            'overdue_bugs': overdue_bugs
        }
        
    except Exception as e:
        logger.error(f"Error getting bug statistics: {str(e)}")
        return {
            'total_bugs': 0,
            'by_status': {},
            'by_severity': {},
            'by_priority': {},
            'recent_bugs': 0,
            'overdue_bugs': 0
        }

def get_bug_statistics_for_user(session, user_id: str, role: str):
    """Get bug statistics limited to what the given user/role can see."""
    try:
        # Base query
        visible_query = session.query(BugReport)
        
        # Apply role-based visibility, mirroring web route logic
        if role in ['admin', 'hr', 'management']:
            pass
        elif role in ['developer']:
            visible_query = visible_query.filter(or_(
                BugReport.assigned_to == user_id,
                BugReport.assigned_to == 'developer',
                BugReport.assigned_to.is_(None),
                BugReport.status.in_(['new', 'assigned', 'in_progress'])
            ))
        elif role in ['designer', 'content_writer']:
            visible_query = visible_query.filter(or_(
                BugReport.assigned_to == user_id,
                BugReport.assigned_to == role,
                BugReport.bug_type.in_(['ui', 'ux', 'content'])
            ))
        elif role == 'tester':
            visible_query = visible_query.filter(or_(
                BugReport.reported_by == user_id,
                BugReport.assigned_to == user_id,
                BugReport.assigned_to == 'tester',
                BugReport.status == 'testing'
            ))
        else:
            visible_query = visible_query.filter(BugReport.reported_by == user_id)
        
        # Totals
        total_bugs = visible_query.count()
        
        # Grouped stats
        status_stats = {k: v for k, v in visible_query.with_entities(BugReport.status, func.count(BugReport.id)).group_by(BugReport.status).all()}
        severity_stats = {k: v for k, v in visible_query.with_entities(BugReport.severity, func.count(BugReport.id)).group_by(BugReport.severity).all()}
        priority_stats = {k: v for k, v in visible_query.with_entities(BugReport.priority, func.count(BugReport.id)).group_by(BugReport.priority).all()}
        
        # Recent and overdue based on visibility
        week_ago = get_ist_now() - timedelta(days=7)
        recent_bugs = visible_query.filter(BugReport.created_at >= week_ago).count()
        
        overdue_bugs = visible_query.filter(
            BugReport.status.in_(['new', 'assigned', 'in_progress']),
            or_(
                and_(BugReport.priority == 'urgent', BugReport.created_at < get_ist_now() - timedelta(days=1)),
                and_(BugReport.priority == 'high', BugReport.created_at < get_ist_now() - timedelta(days=3)),
                and_(BugReport.priority == 'medium', BugReport.created_at < get_ist_now() - timedelta(days=7)),
                and_(BugReport.priority == 'low', BugReport.created_at < get_ist_now() - timedelta(days=14))
            )
        ).count()
        
        return {
            'total_bugs': total_bugs,
            'by_status': status_stats,
            'by_severity': severity_stats,
            'by_priority': priority_stats,
            'recent_bugs': recent_bugs,
            'overdue_bugs': overdue_bugs
        }
    except Exception as e:
        logger.error(f"Error getting scoped bug statistics: {str(e)}")
        return {
            'total_bugs': 0,
            'by_status': {},
            'by_severity': {},
            'by_priority': {},
            'recent_bugs': 0,
            'overdue_bugs': 0
        }

def notify_bug_assignment(session, bug_id, assigned_to):
    """Create notification for bug assignment"""
    try:
        import logging
        logger = logging.getLogger(__name__)
        
        bug = session.get(BugReport, bug_id)
        if not bug:
            return False
        
        # Import here to avoid circular imports
        from utils.discord_messaging import send_discord_notification
        from role_management import DEVELOPER_ROLE_ID, DESIGNER_ROLE_ID, TESTER_ROLE_ID, CONTENT_WRITER_ROLE_ID
        
        # Check if assigned to a role or individual user
        if assigned_to in ['developer', 'tester', 'designer', 'content_writer']:
            # Role-based assignment - notify all users with that role
            role_name = assigned_to
            users_to_notify = []
            
            # Get all users with the specified role
            role_users = session.query(User).filter(
                User.role == role_name,
                User.is_active == True,
                User.discord_id.isnot(None)
            ).all()
            
            # Also get users with Discord roles (if role IDs are configured)
            role_id_mapping = {
                'developer': DEVELOPER_ROLE_ID,
                'designer': DESIGNER_ROLE_ID,
                'tester': TESTER_ROLE_ID,
                'content_writer': CONTENT_WRITER_ROLE_ID
            }
            
            discord_role_id = role_id_mapping.get(role_name)
            if discord_role_id:
                # Get users from Discord role (this would require Discord API integration)
                # For now, we'll rely on the database roles
                pass
            
            # Notify all users with the role
            for user in role_users:
                try:
                    # Create web notification
                    create_web_notification(
                        session=session,
                        user_id=user.discord_id,
                        title=f"Bug Assigned to {role_name.title()} Team: {bug.title}",
                        message=f"A new bug #{bug.id} has been assigned to the {role_name.title()} team with {bug.severity} severity.",
                        notification_type='bug',
                        priority=bug.priority,
                        icon='🐛',
                        color=bug.get_severity_color(),
                        action_url=f"/bugs/{bug.id}",
                        action_text="View Bug",
                        related_id=str(bug.id)
                    )
                    
                    # Send Discord notification
                    severity_emojis = {
                        'low': '🟢',
                        'medium': '🟡',
                        'high': '🟠',
                        'critical': '🔴'
                    }
                    
                    priority_emojis = {
                        'low': '🔵',
                        'medium': '🟡',
                        'high': '🟠',
                        'urgent': '🔴'
                    }
                    
                    role_emojis = {
                        'developer': '👨‍💻',
                        'designer': '🎨',
                        'tester': '🧪',
                        'content_writer': '✍️'
                    }
                    
                    embed_data = {
                        'title': f'🐛 Bug Assigned to {role_name.title()} Team',
                        'description': f'A new bug has been assigned to the **{role_name.title()} Team** and requires your attention.',
                        'fields': [
                            {'name': '🐛 Bug ID', 'value': f'#{bug.id}', 'inline': True},
                            {'name': '📝 Title', 'value': bug.title, 'inline': True},
                            {'name': '🎯 Assigned To', 'value': f'{role_emojis.get(role_name, "👥")} {role_name.title()} Team', 'inline': True},
                            {'name': '⚠️ Severity', 'value': f'{severity_emojis.get(bug.severity, "⚪")} {bug.severity.title()}', 'inline': True},
                            {'name': '🎯 Priority', 'value': f'{priority_emojis.get(bug.priority, "⚪")} {bug.priority.title()}', 'inline': True},
                            {'name': '📊 Status', 'value': f'📋 {bug.status.title()}', 'inline': True},
                            {'name': '📋 Description', 'value': bug.description[:200] + ('...' if len(bug.description) > 200 else ''), 'inline': False},
                            {'name': '🔗 Action Required', 'value': f'Click the link below to view the bug details and start working on it.', 'inline': False}
                        ],
                        'color': {
                            'low': 0x28A745,      # Green
                            'medium': 0xFFC107,   # Yellow
                            'high': 0xFF6B35,     # Orange
                            'critical': 0xDC3545  # Red
                        }.get(bug.severity, 0x6C757D),
                        'footer': 'Bug Reporting System • Team Assignment',
                        'url': f'/bugs/{bug.id}'
                    }
                    
                    send_discord_notification(
                        user.discord_id,
                        'bug_assignment_role',
                        f'🐛 Bug Assigned to {role_name.title()} Team',
                        f'Bug #{bug.id}: {bug.title}',
                        embed_data,
                        bug.priority
                    )
                    
                    logger.info(f"Sent bug assignment notification to {user.name} ({user.discord_id}) for role {role_name}")
                    
                except Exception as e:
                    logger.error(f"Error sending bug assignment notification to {user.name}: {e}")
                    continue
            
            logger.info(f"Sent bug assignment notifications to {len(role_users)} users in {role_name} role")
            
        else:
            # Individual user assignment
            user = session.query(User).filter_by(discord_id=assigned_to).first()
            if not user:
                logger.warning(f"User {assigned_to} not found for bug assignment notification")
                return False
                
            try:
                # Create web notification
                create_web_notification(
                    session=session,
                    user_id=assigned_to,
            title=f"Bug Assigned: {bug.title}",
            message=f"You have been assigned bug #{bug.id} with {bug.severity} severity.",
            notification_type='bug',
            priority=bug.priority,
                    icon='🐛',
            color=bug.get_severity_color(),
            action_url=f"/bugs/{bug.id}",
            action_text="View Bug",
            related_id=str(bug.id)
        )
                
                # Send Discord notification
                severity_emojis = {
                    'low': '🟢',
                    'medium': '🟡',
                    'high': '🟠',
                    'critical': '🔴'
                }
                
                priority_emojis = {
                    'low': '🔵',
                    'medium': '🟡',
                    'high': '🟠',
                    'urgent': '🔴'
                }
                
                embed_data = {
                    'title': '🐛 Bug Assigned to You',
                    'description': f'A new bug has been assigned to you and requires your attention.',
                    'fields': [
                        {'name': '🐛 Bug ID', 'value': f'#{bug.id}', 'inline': True},
                        {'name': '📝 Title', 'value': bug.title, 'inline': True},
                        {'name': '👤 Assigned To', 'value': f'{user.name} (You)', 'inline': True},
                        {'name': '⚠️ Severity', 'value': f'{severity_emojis.get(bug.severity, "⚪")} {bug.severity.title()}', 'inline': True},
                        {'name': '🎯 Priority', 'value': f'{priority_emojis.get(bug.priority, "⚪")} {bug.priority.title()}', 'inline': True},
                        {'name': '📊 Status', 'value': f'📋 {bug.status.title()}', 'inline': True},
                        {'name': '📋 Description', 'value': bug.description[:200] + ('...' if len(bug.description) > 200 else ''), 'inline': False},
                        {'name': '📝 Reporter', 'value': f'{bug.get_reported_by_name(session)}', 'inline': True},
                        {'name': '📅 Created', 'value': f'{bug.created_at.strftime("%Y-%m-%d %H:%M")}', 'inline': True},
                        {'name': '⏳ Age', 'value': f'{bug.get_age_days()} days', 'inline': True}
                    ],
                    'color': {
                        'low': 0x28A745,      # Green
                        'medium': 0xFFC107,   # Yellow
                        'high': 0xFF6B35,     # Orange
                        'critical': 0xDC3545  # Red
                    }.get(bug.severity, 0x6C757D),
                    'footer': 'Bug Reporting System • Personal Assignment',
                    'url': f'/bugs/{bug.id}'
                }
                
                send_discord_notification(
                    assigned_to,
                    'bug_assignment_individual',
                    '🐛 Bug Assigned to You',
                    f'Bug #{bug.id}: {bug.title}',
                    embed_data,
                    bug.priority
                )
                
                logger.info(f"Sent individual bug assignment notification to {user.name} ({assigned_to})")
                
            except Exception as e:
                logger.error(f"Error sending bug assignment notification to {user.name}: {e}")
                return False
        
        return True
        
    except Exception as e:
        logger.error(f"Error creating bug assignment notification: {str(e)}")
        return False

def notify_bug_status_change(session, bug_id, user_id, old_status, new_status):
    """Create notification for bug status change"""
    try:
        bug = session.get(BugReport, bug_id)
        if not bug:
            return False
        
        # Notify reporter
        if bug.reported_by != user_id:
            create_web_notification(
                session=session,
                user_id=bug.reported_by,
                title=f"Bug Updated: {bug.title}",
                message=f"Bug #{bug.id} status changed from '{old_status}' to '{new_status}'.",
                notification_type='bug',
                priority='normal',
                icon='info',
                color=bug.get_status_color(),
                action_url=f"/bugs/{bug.id}",
                action_text="View Bug",
                related_id=str(bug.id)
            )
        
        # Notify assigned developer if different from the user making the change
        if bug.assigned_to and bug.assigned_to != user_id:
            create_web_notification(
                session=session,
                user_id=bug.assigned_to,
                title=f"Bug Updated: {bug.title}",
                message=f"Bug #{bug.id} status changed from '{old_status}' to '{new_status}'.",
                notification_type='bug',
                priority='normal',
                icon='info',
                color=bug.get_status_color(),
                action_url=f"/bugs/{bug.id}",
                action_text="View Bug",
                related_id=str(bug.id)
            )
        
        return True
        
    except Exception as e:
        logger.error(f"Error creating bug status change notification: {str(e)}")
        return False

# Holiday Calendar Model
class Holiday(Base):
    __tablename__ = 'holidays'

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    date = Column(Date, nullable=False, unique=True)
    created_by = Column(String(100), nullable=True)  # Discord User ID of creator
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)

    def __repr__(self):
        return f'<Holiday {self.name} on {self.date}>'

# NEW: Visitor & Meeting Management Models

class Visitor(Base):
    """Model for tracking visitors and guests"""
    __tablename__ = 'visitors'
    
    id = Column(Integer, primary_key=True)
    
    # Visitor Information
    visitor_name = Column(String(200), nullable=False)
    visitor_email = Column(String(200), nullable=True)
    visitor_phone = Column(String(20), nullable=True)
    visitor_company = Column(String(200), nullable=True)
    visitor_designation = Column(String(200), nullable=True)
    
    # Visit Details
    purpose = Column(Text, nullable=False)  # Purpose of visit
    meeting_with = Column(String(200), nullable=True)  # Person they're meeting
    department = Column(String(100), nullable=True)  # Department they're visiting
    
    # Timing
    expected_arrival = Column(DateTime(timezone=True), nullable=True)  # Expected arrival time
    actual_arrival = Column(DateTime(timezone=True), nullable=True)  # Actual arrival time
    departure_time = Column(DateTime(timezone=True), nullable=True)  # When they left
    
    # Status and tracking
    status = Column(String(50), default='expected')  # expected, arrived, departed, cancelled, no_show
    visit_date = Column(Date, nullable=False)  # Date of visit
    
    # Security and access
    visitor_badge_number = Column(String(50), nullable=True)  # Badge issued
    access_level = Column(String(50), default='escorted')  # escorted, unescorted, restricted
    
    # Additional information
    notes = Column(Text, nullable=True)  # Additional notes
    special_requirements = Column(Text, nullable=True)  # Any special requirements
    
    # Administrative
    registered_by = Column(String(100), nullable=False)  # Discord ID of receptionist
    escorted_by = Column(String(100), nullable=True)  # Discord ID of escort
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Database indexes for performance
    __table_args__ = (
        Index('idx_visitor_date', 'visit_date'),
        Index('idx_visitor_status', 'status'),
        Index('idx_visitor_meeting_with', 'meeting_with'),
        Index('idx_visitor_registered_by', 'registered_by'),
        Index('idx_visitor_company', 'visitor_company'),
    )
    
    def get_registered_by_name(self, session):
        """Get display name for receptionist who registered"""
        return get_user_display_name(session, self.registered_by)
    
    def get_escorted_by_name(self, session):
        """Get display name for escort"""
        if self.escorted_by:
            return get_user_display_name(session, self.escorted_by)
        return None
    
    def get_visit_duration(self):
        """Calculate visit duration in minutes"""
        if self.actual_arrival and self.departure_time:
            duration = self.departure_time - self.actual_arrival
            return int(duration.total_seconds() / 60)
        return None
    
    def is_currently_visiting(self):
        """Check if visitor is currently in the building"""
        return (self.status == 'arrived' and 
                self.actual_arrival and 
                not self.departure_time)
    
    def get_status_color(self):
        """Get color for status display"""
        status_colors = {
            'expected': 'blue',
            'arrived': 'green',
            'departed': 'gray',
            'cancelled': 'red',
            'no_show': 'orange'
        }
        return status_colors.get(self.status, 'gray')
    
    def __repr__(self):
        return f'<Visitor {self.visitor_name} - {self.status}>'

class Meeting(Base):
    """Simplified meeting model for essential functionality"""
    __tablename__ = 'meetings'
    
    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    meeting_date = Column(Date, nullable=False)
    start_time = Column(DateTime(timezone=True), nullable=False)
    end_time = Column(DateTime(timezone=True), nullable=False)
    location = Column(String(200), nullable=True)  # Room or virtual link
    organizer_id = Column(String(100), nullable=False)  # Discord ID
    status = Column(String(50), default='scheduled')  # scheduled, completed, cancelled
    created_at = Column(DateTime(timezone=True), default=get_ist_now)
    updated_at = Column(DateTime(timezone=True), default=get_ist_now, onupdate=get_ist_now)
    
    # Database indexes
    __table_args__ = (
        Index('idx_meeting_date', 'meeting_date'),
        Index('idx_meeting_organizer', 'organizer_id'),
        Index('idx_meeting_status', 'status'),
    )
    
    def get_organizer_name(self, session):
        """Get organizer display name"""
        return get_user_display_name(session, self.organizer_id)
    
    def get_duration_minutes(self):
        """Get meeting duration in minutes"""
        if self.start_time and self.end_time:
            return int((self.end_time - self.start_time).total_seconds() / 60)
        return 0
    
    def is_today(self):
        """Check if meeting is today"""
        return self.meeting_date == date.today()
    
    def is_upcoming(self):
        """Check if meeting is upcoming"""
        return self.meeting_date >= date.today() and self.status == 'scheduled'
    
    def get_status_color(self):
        """Get status color class"""
        colors = {
            'scheduled': 'bg-blue-100 text-blue-800',
            'completed': 'bg-green-100 text-green-800',
            'cancelled': 'bg-red-100 text-red-800'
        }
        return colors.get(self.status, 'bg-gray-100 text-gray-800')
    
    def __repr__(self):
        return f'<Meeting {self.title} on {self.meeting_date}>'





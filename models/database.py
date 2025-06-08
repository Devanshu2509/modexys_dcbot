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

# Project Models
class Project(Base):
    __tablename__ = 'projects'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(String(50))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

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

# Employee Models
class Employee(Base):
    __tablename__ = 'employees'
    
    id = Column(Integer, primary_key=True)
    discord_id = Column(String(100), unique=True)  # Discord User ID
    name = Column(String(200))
    email = Column(String(200))
    role = Column(String(100))
    department = Column(String(100))
    join_date = Column(DateTime)
    birth_date = Column(DateTime)
    salary = Column(Float)
    created_at = Column(DateTime, default=get_ist_now)
    updated_at = Column(DateTime, default=get_ist_now, onupdate=get_ist_now)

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
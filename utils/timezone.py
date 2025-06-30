from datetime import datetime
import pytz
import os
import json
import logging

IST = pytz.timezone('Asia/Kolkata')

def get_ist_now() -> datetime:
    """Get current time in IST"""
    return datetime.now(IST)

def format_ist_time(dt: datetime) -> str:
    """Format time in IST format"""
    if dt is None:
        return "N/A"
    return dt.strftime("%I:%M %p IST").lstrip("0")  # Remove leading zero from hour

def format_ist_date(dt: datetime) -> str:
    """Format date in IST format"""
    if dt is None:
        return "N/A"
    return dt.strftime("%B %d, %Y")

def convert_to_ist(dt: datetime) -> datetime:
    """Convert any datetime to IST"""
    if dt.tzinfo is None:
        # If datetime is naive, assume it's in UTC
        dt = pytz.UTC.localize(dt)
    return dt.astimezone(IST)

def ist_to_utc(dt: datetime) -> datetime:
    """Convert IST datetime to UTC"""
    if dt.tzinfo is None:
        # If datetime is naive, assume it's in IST
        dt = IST.localize(dt)
    return dt.astimezone(pytz.UTC)

def parse_ist_datetime(date_str: str, time_str: str = None) -> datetime:
    """Parse date and optional time string to IST datetime"""
    if time_str:
        dt = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    else:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    return IST.localize(dt)

def parse_ist_time(time_str: str) -> datetime:
    """Parse time string to IST datetime"""
    now = get_ist_now()
    time = datetime.strptime(time_str, "%H:%M").time()
    return IST.localize(datetime.combine(now.date(), time)) 

def load_rewards_settings():
    """Load rewards settings from JSON file with fallback defaults - Web App Version"""
    logger = logging.getLogger(__name__)
    
    default_settings = {
        'task_completion_points': 20,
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
    
    try:
        settings_file = 'rewards_settings.json'
        if os.path.exists(settings_file):
            with open(settings_file, 'r') as f:
                saved_settings = json.load(f)
                default_settings.update(saved_settings)
                logger.debug("Loaded rewards settings from JSON file")
        else:
            logger.warning("Rewards settings file not found, using defaults")
    except Exception as e:
        logger.error(f"Error loading rewards settings: {e}")
    
    return default_settings

def calculate_user_level(points: int) -> int:
    """Calculate user level based on points using current settings"""
    settings = load_rewards_settings()
    points_per_level = settings.get('points_per_level', 100)
    max_level = settings.get('max_level', 20)
    
    calculated_level = (points // points_per_level) + 1
    return min(calculated_level, max_level) 
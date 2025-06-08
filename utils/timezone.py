from datetime import datetime
import pytz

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
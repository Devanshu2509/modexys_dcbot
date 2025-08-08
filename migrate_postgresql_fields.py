#!/usr/bin/env python3

import os
import sys
from datetime import datetime

# Add the models directory to the Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'models'))

def migrate_postgresql():
    """Apply PostgreSQL database migrations for new employee fields and visitor/meeting management"""
    
    try:
        # Import database models
        from models.database import get_db_session
        from sqlalchemy import text
        
        print(f"🔄 Connecting to PostgreSQL database...")
        
        # Get a database session
        session = get_db_session()
        
        print("✅ Database connection established")
        
        # Check current table structure
        result = session.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'users' AND table_schema = 'public'
        """))
        
        columns = [row[0] for row in result.fetchall()]
        
        print(f"📋 Current columns: {len(columns)} columns")
        
        migrations_applied = []
        
        # Check and add new fields
        if 'previous_organisation' not in columns:
            print("➕ Adding previous_organisation column...")
            session.execute(text("ALTER TABLE users ADD COLUMN previous_organisation VARCHAR(200)"))
            session.commit()
            migrations_applied.append("Added previous_organisation")
        else:
            print("✅ previous_organisation column already exists")
        
        if 'background_verification_status' not in columns:
            print("➕ Adding background_verification_status column...")
            session.execute(text("ALTER TABLE users ADD COLUMN background_verification_status VARCHAR(50)"))
            session.commit()
            migrations_applied.append("Added background_verification_status")
        else:
            print("✅ background_verification_status column already exists")
        
        # Check if driving_license_number exists (note about removal)
        if 'driving_license_number' in columns:
            print("⚠️  driving_license_number column found - still exists but not used by application")
            migrations_applied.append("Noted driving_license_number (column exists but unused)")
        
        # --- LEAVE REQUESTS: Add half_day column ---
        result = session.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'leave_requests' AND table_schema = 'public'
        """))
        leave_columns = [row[0] for row in result.fetchall()]
        if 'half_day' not in leave_columns:
            print("➕ Adding half_day column to leave_requests...")
            session.execute(text("ALTER TABLE leave_requests ADD COLUMN half_day BOOLEAN DEFAULT FALSE"))
            session.commit()
            migrations_applied.append("Added half_day to leave_requests")
        else:
            print("✅ half_day column already exists in leave_requests")

        # --- LEAVE REQUESTS: Add half_day_type column ---
        if 'half_day_type' not in leave_columns:
            print("➕ Adding half_day_type column to leave_requests...")
            session.execute(text("ALTER TABLE leave_requests ADD COLUMN half_day_type VARCHAR(10)"))
            session.commit()
            migrations_applied.append("Added half_day_type to leave_requests")
        else:
            print("✅ half_day_type column already exists in leave_requests")

        # --- HOLIDAYS: Create holidays table if not exists ---
        result = session.execute(text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'holidays' AND table_schema = 'public'
            )
        """))
        holidays_exists = result.scalar()
        if not holidays_exists:
            print("➕ Creating holidays table...")
            session.execute(text("""
                CREATE TABLE holidays (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(200) NOT NULL,
                    date DATE NOT NULL UNIQUE,
                    created_by VARCHAR(100),
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            session.commit()
            migrations_applied.append("Created holidays table")
        else:
            print("✅ holidays table already exists")
        
        # --- VISITORS: Create visitors table if not exists ---
        result = session.execute(text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'visitors' AND table_schema = 'public'
            )
        """))
        visitors_exists = result.scalar()
        if not visitors_exists:
            print("➕ Creating visitors table...")
            session.execute(text("""
                CREATE TABLE visitors (
                    id SERIAL PRIMARY KEY,
                    visitor_name VARCHAR(200) NOT NULL,
                    visitor_email VARCHAR(200),
                    visitor_phone VARCHAR(20),
                    visitor_company VARCHAR(200),
                    visitor_designation VARCHAR(200),
                    purpose TEXT NOT NULL,
                    meeting_with VARCHAR(200),
                    department VARCHAR(100),
                    expected_arrival TIMESTAMP,
                    actual_arrival TIMESTAMP,
                    departure_time TIMESTAMP,
                    status VARCHAR(50) DEFAULT 'expected',
                    visit_date DATE NOT NULL,
                    visitor_badge_number VARCHAR(50),
                    access_level VARCHAR(50) DEFAULT 'escorted',
                    notes TEXT,
                    special_requirements TEXT,
                    registered_by VARCHAR(100) NOT NULL,
                    escorted_by VARCHAR(100),
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            session.commit()
            migrations_applied.append("Created visitors table")
        else:
            print("✅ visitors table already exists")
        
        # --- MEETINGS: Create meetings table if not exists ---
        result = session.execute(text("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables 
                WHERE table_name = 'meetings' AND table_schema = 'public'
            )
        """))
        meetings_exists = result.scalar()
        if not meetings_exists:
            print("➕ Creating meetings table...")
            session.execute(text("""
                CREATE TABLE meetings (
                    id SERIAL PRIMARY KEY,
                    title VARCHAR(200) NOT NULL,
                    description TEXT,
                    meeting_type VARCHAR(50) DEFAULT 'internal',
                    scheduled_date DATE NOT NULL,
                    start_time TIMESTAMP NOT NULL,
                    end_time TIMESTAMP NOT NULL,
                    duration_minutes INTEGER,
                    meeting_room VARCHAR(100),
                    meeting_link VARCHAR(500),
                    setup_requirements TEXT,
                    organizer_id VARCHAR(100) NOT NULL,
                    participants TEXT,
                    external_participants TEXT,
                    status VARCHAR(50) DEFAULT 'scheduled',
                    actual_start_time TIMESTAMP,
                    actual_end_time TIMESTAMP,
                    agenda TEXT,
                    minutes TEXT,
                    action_items TEXT,
                    priority VARCHAR(50) DEFAULT 'normal',
                    is_recurring BOOLEAN DEFAULT FALSE,
                    recurrence_pattern VARCHAR(100),
                    created_at TIMESTAMP,
                    updated_at TIMESTAMP
                )
            """))
            session.commit()
            migrations_applied.append("Created meetings table")
        else:
            print("✅ meetings table already exists")
        
        # --- Create indexes for visitors table ---
        if not visitors_exists:
            print("➕ Creating indexes for visitors table...")
            session.execute(text("CREATE INDEX idx_visitors_visit_date ON visitors(visit_date)"))
            session.execute(text("CREATE INDEX idx_visitors_status ON visitors(status)"))
            session.execute(text("CREATE INDEX idx_visitors_registered_by ON visitors(registered_by)"))
            session.execute(text("CREATE INDEX idx_visitors_expected_arrival ON visitors(expected_arrival)"))
            session.execute(text("CREATE INDEX idx_visitors_actual_arrival ON visitors(actual_arrival)"))
            session.commit()
            migrations_applied.append("Created visitors table indexes")
        else:
            print("✅ visitors table indexes already exist")
        
        # --- Create indexes for meetings table ---
        if not meetings_exists:
            print("➕ Creating indexes for meetings table...")
            session.execute(text("CREATE INDEX idx_meetings_scheduled_date ON meetings(scheduled_date)"))
            session.execute(text("CREATE INDEX idx_meetings_status ON meetings(status)"))
            session.execute(text("CREATE INDEX idx_meetings_organizer_id ON meetings(organizer_id)"))
            session.execute(text("CREATE INDEX idx_meetings_start_time ON meetings(start_time)"))
            session.execute(text("CREATE INDEX idx_meetings_end_time ON meetings(end_time)"))
            session.execute(text("CREATE INDEX idx_meetings_meeting_type ON meetings(meeting_type)"))
            session.commit()
            migrations_applied.append("Created meetings table indexes")
        else:
            print("✅ meetings table indexes already exist")
        
        # Verify changes
        result = session.execute(text("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name = 'users' AND table_schema = 'public'
        """))
        
        new_columns = [row[0] for row in result.fetchall()]
        
        print(f"📋 Updated columns: {len(new_columns)} columns")
        
        # Check if new tables were created
        result = session.execute(text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name IN ('visitors', 'meetings', 'holidays')
            ORDER BY table_name
        """))
        
        new_tables = [row[0] for row in result.fetchall()]
        print(f"📋 Available tables: {new_tables}")
        
        if migrations_applied:
            print(f"✅ Migration completed successfully!")
            for migration in migrations_applied:
                print(f"   • {migration}")
        else:
            print("✅ Database already up to date - no migrations needed")
        
        session.close()
        return True
        
    except Exception as e:
        print(f"❌ Migration error: {e}")
        print(f"Error type: {type(e).__name__}")
        return False

if __name__ == "__main__":
    print("=== PostgreSQL Employee Fields & Visitor/Meeting Management Migration ===")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    success = migrate_postgresql()
    
    print()
    if success:
        print("🎉 Migration completed successfully!")
        print("💡 You can now restart your web application.")
        print("📋 New features available:")
        print("   • Visitor management system")
        print("   • Meeting management system")
        print("   • Receptionist role permissions")
    else:
        print("💥 Migration failed!")
        print("🔧 Please check the error messages above.")
    
    print(f"Finished at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}") 
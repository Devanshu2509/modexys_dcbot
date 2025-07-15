#!/usr/bin/env python3
"""
Setup script for HR Portal Web Application
Creates the initial admin user and prepares the database.
"""

import os
import sys
from getpass import getpass
from werkzeug.security import generate_password_hash
from models.database import get_db_session, User, Base
from sqlalchemy import create_engine
from dotenv import load_dotenv

load_dotenv()

def create_database():
    """Create database tables if they don't exist"""
    database_url = os.getenv('DATABASE_URL')
    
    if not database_url:
        db_path = os.path.join(os.path.dirname(__file__), 'data', 'hrbot.db')
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        database_url = f'sqlite:///{db_path}'
    else:
        if database_url.startswith('postgres://'):
            database_url = database_url.replace('postgres://', 'postgresql://', 1)
    
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    print("✅ Database tables created successfully!")

def create_admin_user():
    """Create the initial admin user"""
    print("\n🔧 Setting up initial admin user...")
    
    # Get admin details
    name = input("Admin Name: ").strip()
    email = input("Admin Email: ").strip()
    
    # Validate email
    if not email or '@' not in email:
        print("❌ Please enter a valid email address.")
        return False
    
    # Get password
    while True:
        password = getpass("Admin Password (min 8 characters): ")
        if len(password) < 8:
            print("❌ Password must be at least 8 characters long.")
            continue
        
        confirm_password = getpass("Confirm Password: ")
        if password != confirm_password:
            print("❌ Passwords don't match. Please try again.")
            continue
        break
    
    # Optional Discord ID
    discord_id = input("Discord User ID (optional, for linking): ").strip()
    if not discord_id:
        discord_id = None
    
    # Create admin user
    session = get_db_session()
    try:
        # Check if user already exists
        existing_user = session.query(User).filter_by(email=email).first()
        if existing_user:
            print(f"❌ User with email {email} already exists!")
            return False
        
        # Create new admin user
        admin_user = User(
            name=name,
            email=email,
            password_hash=generate_password_hash(password),
            role='admin',
            discord_id=discord_id,
            is_active=True
        )
        
        session.add(admin_user)
        session.commit()
        
        print(f"✅ Admin user '{name}' created successfully!")
        print(f"   Email: {email}")
        print(f"   Role: admin")
        if discord_id:
            print(f"   Discord ID: {discord_id}")
        
        return True
        
    except Exception as e:
        session.rollback()
        print(f"❌ Error creating admin user: {e}")
        return False
    finally:
        session.close()

def create_sample_users():
    """Create sample users for testing"""
    response = input("\n🧪 Would you like to create sample users for testing? (y/N): ").strip().lower()
    if response != 'y':
        return
    
    sample_users = [
        {"name": "HR Manager", "email": "hr@company.com", "role": "hr", "password": "hrpass123"},
        {"name": "John Manager", "email": "manager@company.com", "role": "management", "password": "mgr123"},
        {"name": "Jane Employee", "email": "employee@company.com", "role": "employee", "password": "emp123"},
    ]
    
    session = get_db_session()
    try:
        for user_data in sample_users:
            existing_user = session.query(User).filter_by(email=user_data["email"]).first()
            if not existing_user:
                user = User(
                    name=user_data["name"],
                    email=user_data["email"],
                    password_hash=generate_password_hash(user_data["password"]),
                    role=user_data["role"],
                    is_active=True
                )
                session.add(user)
                print(f"✅ Created sample user: {user_data['name']} ({user_data['email']})")
        
        session.commit()
        print("✅ Sample users created successfully!")
        print("\n📋 Sample Login Credentials:")
        for user_data in sample_users:
            print(f"   {user_data['email']} / {user_data['password']} ({user_data['role']})")
        
    except Exception as e:
        session.rollback()
        print(f"❌ Error creating sample users: {e}")
    finally:
        session.close()

def fix_discord_id_constraint():
    """Fix existing empty discord_id values by converting them to NULL"""
    print("\n🔧 Fixing existing discord_id constraint issues...")
    
    session = get_db_session()
    try:
        # Find all users with empty string discord_id
        users_with_empty_discord_id = session.query(User).filter(
            User.discord_id == ''
        ).all()
        
        if users_with_empty_discord_id:
            print(f"Found {len(users_with_empty_discord_id)} users with empty discord_id")
            
            for user in users_with_empty_discord_id:
                print(f"  - Fixing user: {user.name} (ID: {user.id})")
                user.discord_id = None
            
            session.commit()
            print(f"✅ Fixed {len(users_with_empty_discord_id)} users with empty discord_id")
        else:
            print("✅ No discord_id issues found")
        
        return True
        
    except Exception as e:
        session.rollback()
        print(f"❌ Error fixing discord_id constraint: {e}")
        return False
    finally:
        session.close()

def setup_environment():
    """Setup environment file"""
    env_file = '.env'
    
    if not os.path.exists(env_file):
        print(f"\n⚙️  Creating {env_file} file...")
        
        with open(env_file, 'w') as f:
            f.write("# Discord Bot Configuration\n")
            f.write("DISCORD_TOKEN=your_discord_bot_token_here\n")
            f.write("APPLICATION_ID=your_discord_application_id_here\n")
            f.write("\n# Database Configuration\n")
            f.write("# DATABASE_URL=sqlite:///data/hrbot.db\n")
            f.write("# DATABASE_URL=postgresql://user:pass@localhost/dbname\n")
            f.write("\n# Flask Web App Configuration\n")
            f.write("FLASK_SECRET_KEY=your_super_secret_key_change_this_in_production\n")
            f.write("FLASK_ENV=development\n")
        
        print(f"✅ {env_file} created! Please update it with your actual configuration.")
    else:
        print(f"✅ {env_file} already exists.")

def main():
    """Main setup function"""
    print("🚀 HR Portal Setup Wizard")
    print("=" * 50)
    
    try:
        # Create database
        create_database()
        
        # Setup environment
        setup_environment()
        
        # Fix existing discord_id constraint issues
        fix_discord_id_constraint()
        
        # Create admin user
        if not create_admin_user():
            print("❌ Failed to create admin user. Exiting...")
            sys.exit(1)
        
        # Create sample users
        create_sample_users()
        
        print("\n🎉 Setup completed successfully!")
        print("\n📋 Next Steps:")
        print("1. Update your .env file with proper Discord bot credentials")
        print("2. Install dependencies: pip install -r requirements.txt")
        print("3. Start the web app: python web_app.py")
        print("4. Start the Discord bot: python bot.py")
        print("5. Access the web portal at: http://localhost:5000")
        
        print(f"\n🔐 You can now login with:")
        print(f"   Email: {input('Admin Email: ')}")
        print(f"   Password: [the password you entered]")
        
    except Exception as e:
        print(f"❌ Setup failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main() 
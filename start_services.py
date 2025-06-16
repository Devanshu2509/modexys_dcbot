#!/usr/bin/env python3
"""
Startup script to run Discord bot, web application, and Discord messaging service
"""

import os
import sys
import subprocess
import signal
import time
from threading import Thread

def run_bot():
    """Run the Discord bot"""
    try:
        subprocess.run([sys.executable, "bot.py"], check=True)
    except subprocess.CalledProcessError:
        print("❌ Discord bot process failed")
    except KeyboardInterrupt:
        print("🛑 Discord bot stopped")

def run_web_app():
    """Run the web application"""
    try:
        subprocess.run([sys.executable, "web_app.py"], check=True)
    except subprocess.CalledProcessError:
        print("❌ Web app process failed")
    except KeyboardInterrupt:
        print("🛑 Web app stopped")

def run_discord_service():
    """Run the Discord messaging service"""
    try:
        subprocess.run([sys.executable, "discord_service.py"], check=True)
    except subprocess.CalledProcessError:
        print("❌ Discord messaging service failed")
    except KeyboardInterrupt:
        print("🛑 Discord messaging service stopped")

def signal_handler(sig, frame):
    """Handle Ctrl+C gracefully"""
    print("\n🛑 Shutting down services...")
    sys.exit(0)

def main():
    """Main function to start all services"""
    print("🚀 Starting HR Management System")
    print("=" * 50)
    
    # Check if setup has been run
    if not os.path.exists('.env'):
        print("❌ Environment file not found!")
        print("Please run: python setup_admin.py")
        sys.exit(1)
    
    # Register signal handler for graceful shutdown
    signal.signal(signal.SIGINT, signal_handler)
    
    print("📱 Starting web application on http://localhost:5000")
    web_thread = Thread(target=run_web_app, daemon=True)
    web_thread.start()
    
    # Give web app time to start
    time.sleep(2)
    
    print("📬 Starting Discord messaging service")
    discord_service_thread = Thread(target=run_discord_service, daemon=True)
    discord_service_thread.start()
    
    # Give Discord service time to start
    time.sleep(2)
    
    print("🤖 Starting Discord bot")
    bot_thread = Thread(target=run_bot, daemon=True)
    bot_thread.start()
    
    print("\n✅ All services are starting up...")
    print("📝 Access the web portal at: http://localhost:5000")
    print("🤖 Discord bot is connecting to Discord")
    print("📬 Discord messaging service is processing notifications")
    print("\nPress Ctrl+C to stop all services")
    
    try:
        # Keep the main thread alive
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Received shutdown signal")
        print("⏳ Waiting for services to stop...")
        time.sleep(3)
        print("✅ Services stopped successfully")

if __name__ == "__main__":
    main() 
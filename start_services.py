#!/usr/bin/env python3
"""
Enhanced startup script to run Discord bot, web application, and Discord messaging service
"""

import os
import sys
import subprocess
import signal
import time
import threading
import psutil
from datetime import datetime

class ServiceManager:
    def __init__(self):
        self.processes = {}
        self.running = True
        self.startup_order = [
            ('web_app', 'web_app.py', '📱 Web Application', 'http://localhost:5000'),
            ('discord_service', 'discord_service.py', '📬 Discord Messaging Service', None),
            ('discord_bot', 'bot.py', '🤖 Discord Bot', None)
        ]
    
    def log(self, message, level="INFO"):
        """Log messages with timestamp"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"[{timestamp}] {level}: {message}")
    
    def check_environment(self):
        """Check if environment is properly configured"""
        if not os.path.exists('.env'):
            self.log("Environment file not found!", "ERROR")
            self.log("Please run: python3 setup_admin.py", "ERROR")
            return False
        
        # Check if required files exist
        required_files = ['web_app.py', 'discord_service.py', 'bot.py']
        for file in required_files:
            if not os.path.exists(file):
                self.log(f"Required file {file} not found!", "ERROR")
                return False
        
        return True
    
    def start_service(self, service_name, script_name, display_name, url=None):
        """Start a service and monitor it"""
        try:
            self.log(f"Starting {display_name}...")
            
            # Start the process
            process = subprocess.Popen(
                [sys.executable, script_name],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            self.processes[service_name] = {
                'process': process,
                'name': display_name,
                'script': script_name,
                'url': url,
                'start_time': datetime.now()
            }
            
            # Give the service time to start
            time.sleep(2)
            
            # Check if process is still running
            if process.poll() is None:
                self.log(f"✅ {display_name} started successfully (PID: {process.pid})")
                if url:
                    self.log(f"   🌐 Access at: {url}")
                return True
            else:
                stdout, stderr = process.communicate()
                self.log(f"❌ {display_name} failed to start", "ERROR")
                if stderr:
                    self.log(f"   Error: {stderr.strip()}", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"❌ Failed to start {display_name}: {e}", "ERROR")
            return False
    
    def monitor_services(self):
        """Monitor running services and restart if needed"""
        while self.running:
            time.sleep(10)  # Check every 10 seconds
            
            for service_name, service_info in self.processes.items():
                process = service_info['process']
                
                if process.poll() is not None:  # Process has terminated
                    self.log(f"⚠️  {service_info['name']} has stopped unexpectedly", "WARNING")
                    
                    # Try to restart the service
                    self.log(f"🔄 Attempting to restart {service_info['name']}...")
                    success = self.start_service(
                        service_name,
                        service_info['script'],
                        service_info['name'],
                        service_info['url']
                    )
                    
                    if not success:
                        self.log(f"❌ Failed to restart {service_info['name']}", "ERROR")
    
    def show_status(self):
        """Show status of all services"""
        print("\n" + "=" * 60)
        print("📊 SERVICE STATUS")
        print("=" * 60)
        
        for service_name, service_info in self.processes.items():
            process = service_info['process']
            status = "🟢 RUNNING" if process.poll() is None else "🔴 STOPPED"
            uptime = datetime.now() - service_info['start_time']
            
            print(f"{service_info['name']:<25} {status}")
            print(f"  └─ PID: {process.pid if process.poll() is None else 'N/A'}")
            print(f"  └─ Uptime: {str(uptime).split('.')[0]}")
            if service_info['url']:
                print(f"  └─ URL: {service_info['url']}")
            print()
    
    def stop_all_services(self):
        """Stop all running services"""
        self.running = False
        self.log("🛑 Stopping all services...")
        
        for service_name, service_info in self.processes.items():
            process = service_info['process']
            
            if process.poll() is None:  # Process is still running
                self.log(f"Stopping {service_info['name']}...")
                
                try:
                    # Try graceful shutdown first
                    process.terminate()
                    
                    # Wait up to 5 seconds for graceful shutdown
                    try:
                        process.wait(timeout=5)
                        self.log(f"✅ {service_info['name']} stopped gracefully")
                    except subprocess.TimeoutExpired:
                        # Force kill if graceful shutdown fails
                        self.log(f"⚠️  Force killing {service_info['name']}...")
                        process.kill()
                        process.wait()
                        self.log(f"✅ {service_info['name']} force stopped")
                        
                except Exception as e:
                    self.log(f"❌ Error stopping {service_info['name']}: {e}", "ERROR")
    
    def signal_handler(self, sig, frame):
        """Handle Ctrl+C gracefully"""
        print("\n")
        self.log("Received shutdown signal")
        self.stop_all_services()
        self.log("All services stopped successfully")
        sys.exit(0)
    
    def start_all_services(self):
        """Start all services in the correct order"""
        print("🚀 Starting HR Management System")
        print("=" * 60)
        
        # Check environment
        if not self.check_environment():
            sys.exit(1)
        
        # Register signal handler for graceful shutdown
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)
        
        # Start services in order
        failed_services = []
        for service_name, script_name, display_name, url in self.startup_order:
            success = self.start_service(service_name, script_name, display_name, url)
            if not success:
                failed_services.append(display_name)
            
            # Add delay between service starts
            time.sleep(3)
        
        if failed_services:
            self.log(f"⚠️  Some services failed to start: {', '.join(failed_services)}", "WARNING")
        else:
            self.log("✅ All services started successfully!")
        
        # Show initial status
        self.show_status()
        
        # Start monitoring thread
        monitor_thread = threading.Thread(target=self.monitor_services, daemon=True)
        monitor_thread.start()
        
        print("💡 Commands:")
        print("  • Press Ctrl+C to stop all services")
        print("  • Check logs in discord_service.log")
        print("  • Web app logs will appear in terminal")
        print("\n⏳ Services are running... (monitoring every 10 seconds)")
        
        try:
            # Keep the main thread alive and show periodic status
            while True:
                time.sleep(30)  # Show status every 30 seconds
                if self.running:
                    self.show_status()
        except KeyboardInterrupt:
            pass  # Handled by signal_handler

def main():
    """Main function"""
    service_manager = ServiceManager()
    service_manager.start_all_services()

if __name__ == "__main__":
    main() 
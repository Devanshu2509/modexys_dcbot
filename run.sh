#!/bin/bash

# HR Management System Startup Script
# This script starts all three services: Web App, Discord Bot, and Discord Messaging Service

echo "🚀 Starting HR Management System..."
echo "=================================="

# Check if Python 3 is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed or not in PATH"
    exit 1
fi

# Check if virtual environment should be activated
if [ -f "venv/bin/activate" ]; then
    echo "📦 Activating virtual environment..."
    source venv/bin/activate
fi

# Start the service manager
echo "🔧 Starting service manager..."
python3 start_services.py 
# Installation Guide for Ubuntu 22.04 (1GB RAM)

## Prerequisites

- Fresh Ubuntu 22.04 LTS server
- 1GB RAM, 30GB storage
- Root or sudo access
- Discord bot token and OAuth credentials

## Step 1: System Preparation

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Create swap file (CRITICAL for 1GB RAM)
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Verify swap
free -h
```

## Step 2: Install Dependencies

```bash
# Install Python 3.11
sudo apt install software-properties-common -y
sudo add-apt-repository ppa:deadsnakes/ppa -y
sudo apt update
sudo apt install python3.11 python3.11-venv python3.11-dev python3-pip -y

# Install PostgreSQL
sudo apt install postgresql postgresql-contrib -y

# Install Nginx and utilities
sudo apt install nginx git curl htop -y
```

## Step 3: Database Setup

```bash
# Setup PostgreSQL
sudo -u postgres psql

# Run these commands in PostgreSQL:
CREATE DATABASE hrbot_db;
CREATE USER hrbot_user WITH PASSWORD 'your_secure_password_here';
GRANT ALL PRIVILEGES ON DATABASE hrbot_db TO hrbot_user;
ALTER USER hrbot_user CREATEDB;
\q

# Test connection
psql -h localhost -U hrbot_user -d hrbot_db
```

## Step 4: Application Setup

```bash
# Clone repository
cd /home/ubuntu
git clone https://github.com/yourusername/DiscordBot.git
cd DiscordBot

# Create virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
pip install gunicorn
```

## Step 5: Configuration

Create `.env` file:
```bash
nano .env
```

Add configuration:
```env
# Database
DATABASE_URL=postgresql://hrbot_user:your_secure_password_here@localhost/hrbot_db

# Discord
DISCORD_TOKEN=your_discord_bot_token
DISCORD_CLIENT_ID=your_discord_client_id
DISCORD_CLIENT_SECRET=your_discord_client_secret
DISCORD_REDIRECT_URI=http://your-server-ip/auth/discord/callback

# Flask
SECRET_KEY=your_very_long_random_secret_key_here
FLASK_ENV=production
```

## Step 6: Initialize Database

```bash
source venv/bin/activate
python -c "from models.database import create_tables; create_tables()"
python setup_admin.py  # Optional: create admin user
```

## Step 7: Create Services

Create web service:
```bash
sudo nano /etc/systemd/system/hrbot-web.service
```

```ini
[Unit]
Description=HR Bot Web Application
After=network.target

[Service]
Type=exec
User=ubuntu
Group=ubuntu
WorkingDirectory=/home/ubuntu/DiscordBot
Environment=PATH=/home/ubuntu/DiscordBot/venv/bin
ExecStart=/home/ubuntu/DiscordBot/venv/bin/gunicorn -b 127.0.0.1:8000 -w 1 web_app:app
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Create Discord bot service:
```bash
sudo nano /etc/systemd/system/hrbot-discord.service
```

```ini
[Unit]
Description=HR Bot Discord Application
After=network.target

[Service]
Type=exec
User=ubuntu
Group=ubuntu
WorkingDirectory=/home/ubuntu/DiscordBot
Environment=PATH=/home/ubuntu/DiscordBot/venv/bin
ExecStart=/home/ubuntu/DiscordBot/venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

## Step 8: Configure Nginx

```bash
sudo nano /etc/nginx/sites-available/hrbot
```

```nginx
server {
    listen 80;
    server_name your-server-ip;

    client_max_body_size 10M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /static/ {
        alias /home/ubuntu/DiscordBot/static/;
        expires 1d;
    }
}
```

## Step 9: Start Services

```bash
# Enable services
sudo systemctl daemon-reload
sudo systemctl enable hrbot-web
sudo systemctl enable hrbot-discord
sudo systemctl enable nginx

# Configure Nginx
sudo ln -s /etc/nginx/sites-available/hrbot /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t

# Start services
sudo systemctl start hrbot-web
sudo systemctl start hrbot-discord
sudo systemctl start nginx
```

## Step 10: Verify Installation

```bash
# Check service status
sudo systemctl status hrbot-web
sudo systemctl status hrbot-discord
sudo systemctl status nginx

# Check logs
sudo journalctl -u hrbot-web -f
sudo journalctl -u hrbot-discord -f

# Test web access
curl http://localhost

# Check memory usage
free -h
```

## Troubleshooting

### Services not starting:
```bash
sudo systemctl status hrbot-web
sudo journalctl -u hrbot-web
```

### Database connection issues:
```bash
psql -h localhost -U hrbot_user -d hrbot_db
sudo systemctl status postgresql
```

### High memory usage:
```bash
# Monitor memory
htop
free -h

# Restart services
sudo systemctl restart hrbot-web hrbot-discord
```

## Maintenance Commands

```bash
# Update application
cd /home/ubuntu/DiscordBot
git pull origin main
source venv/bin/activate
pip install -r requirements.txt
sudo systemctl restart hrbot-web hrbot-discord

# Backup database
pg_dump -h localhost -U hrbot_user hrbot_db > backup_$(date +%Y%m%d).sql

# Check logs
sudo journalctl -u hrbot-web --since "1 hour ago"
sudo journalctl -u hrbot-discord --since "1 hour ago"
```

Your application should now be accessible at `http://your-server-ip`

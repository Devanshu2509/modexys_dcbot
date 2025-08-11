# 🤖 HR Management Discord Bot + Web Application

A comprehensive employee management system combining a Discord bot and Flask web application for modern workplace automation.

![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![Discord.py](https://img.shields.io/badge/Discord.py-2.3.2+-green.svg)
![Flask](https://img.shields.io/badge/Flask-2.3.3+-red.svg)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-14+-orange.svg)

> **Perfect for small to medium teams (5-100 employees) looking to streamline HR operations with Discord integration.**

## 🚀 Features

### Discord Bot Features
- **Employee Management**: Create, update, and manage employee profiles
- **Attendance Tracking**: Check-in/out system with detailed reporting
- **Leave Management**: Request, approve, and track employee leaves
- **Task Management**: Assign and track project tasks
- **Payroll System**: Salary slip generation and management
- **Bug Reporting**: Comprehensive bug tracking system
- **Gamification**: Points, rewards, and leaderboards
- **Social Features**: Virtual treats, celebrations, and team building
- **Meeting Management**: Schedule and track meetings
- **Visitor Management**: Track office visitors
- **Project Tracking**: Comprehensive project management

### Web Application Features
- **Modern Dashboard**: Real-time analytics and insights
- **Role-Based Access Control**: Admin, HR, Management, and Employee roles
- **Attendance Portal**: Web-based check-in/out with WFH support
- **Enhanced Task Management**: Kanban board and list views with detail modals
- **Leave Portal**: Self-service leave requests and approvals
- **Payroll Management**: Salary slip generation and history
- **Employee Directory**: Comprehensive employee profiles
- **Reports & Analytics**: Detailed reporting across all modules
- **Notification System**: Real-time web and Discord notifications
- **Mobile Responsive**: Works seamlessly on all devices

## 🔧 System Requirements

### Minimum (Testing/1GB RAM)
- **OS**: Ubuntu 22.04 LTS
- **RAM**: 1GB (t2.micro compatible)
- **Storage**: 30GB
- **CPU**: 1 vCPU
- **Users**: 3-5 concurrent

### Recommended (Production)
- **OS**: Ubuntu 22.04 LTS
- **RAM**: 2-4GB
- **Storage**: 50GB SSD
- **CPU**: 2 vCPU
- **Users**: 30+ concurrent

### Software Requirements
- Python 3.11+
- PostgreSQL 14+ (SQLite for testing)
- Nginx
- Git

## 📦 Installation Guide

### Quick Setup for Ubuntu 22.04 (1GB RAM)

#### 1. System Preparation
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Create swap file (CRITICAL for 1GB RAM)
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

#### 2. Install Dependencies
```bash
# Install Python 3.11
sudo apt install software-properties-common -y
sudo add-apt-repository ppa:deadsnakes/ppa -y
sudo apt update
sudo apt install python3.11 python3.11-venv python3.11-dev python3-pip -y

# Install PostgreSQL and Nginx
sudo apt install postgresql postgresql-contrib nginx git htop -y
```

#### 3. Database Setup
```bash
# Setup PostgreSQL
sudo -u postgres psql

# In PostgreSQL console:
CREATE DATABASE hrbot_db;
CREATE USER hrbot_user WITH PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE hrbot_db TO hrbot_user;
ALTER USER hrbot_user CREATEDB;
\q
```

#### 4. Application Setup
```bash
# Clone repository
cd /home/ubuntu
git clone https://github.com/yourusername/DiscordBot.git
cd DiscordBot

# Setup Python environment
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install gunicorn
```

#### 5. Configuration
Create `.env` file:
```env
# Database
DATABASE_URL=postgresql://hrbot_user:your_secure_password@localhost/hrbot_db

# Discord
DISCORD_TOKEN=your_discord_bot_token
DISCORD_CLIENT_ID=your_discord_client_id
DISCORD_CLIENT_SECRET=your_discord_client_secret
DISCORD_REDIRECT_URI=http://your-server-ip/auth/discord/callback

# Flask
SECRET_KEY=your_very_long_random_secret_key_here
FLASK_ENV=production
```

#### 6. Initialize Database
```bash
source venv/bin/activate
python -c "from models.database import create_tables; create_tables()"
python setup_admin.py  # Optional: create admin user
```

#### 7. Create System Services

**Web Application Service:**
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

**Discord Bot Service:**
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

#### 8. Configure Nginx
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

#### 9. Start Services
```bash
# Enable services
sudo systemctl daemon-reload
sudo systemctl enable hrbot-web hrbot-discord nginx

# Configure Nginx
sudo ln -s /etc/nginx/sites-available/hrbot /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t

# Start services
sudo systemctl start hrbot-web hrbot-discord nginx
```

#### 10. Verify Installation
```bash
# Check service status
sudo systemctl status hrbot-web hrbot-discord nginx

# Test web access
curl http://localhost

# Check memory usage
free -h
```

## 🔑 Discord Bot Setup

### 1. Create Discord Application
1. Go to [Discord Developer Portal](https://discord.com/developers/applications)
2. Create new application → Bot section → Create bot
3. Copy bot token
4. Enable "Message Content Intent" and "Server Members Intent"

### 2. OAuth2 Configuration
1. Go to OAuth2 section
2. Add redirect URI: `http://your-server-ip/auth/discord/callback`
3. Copy Client ID and Client Secret

### 3. Invite Bot
1. Use OAuth2 URL Generator
2. Select bot scope + necessary permissions
3. Invite to your Discord server

## 📖 Usage Guide

### Discord Commands

#### Employee Commands
- `/checkin` - Record check-in time
- `/checkout` - Record check-out time
- `/my_tasks` - View assigned tasks
- `/request_leave` - Submit leave request
- `/points` - Check gamification points
- `/give_chocolate` - Send virtual treat

#### Manager Commands
- `/create_task` - Create and assign tasks
- `/create_project` - Create new projects
- `/team_attendance` - View team attendance

#### HR Commands
- `/approve_leave` - Approve/reject leave requests
- `/create_employee` - Add new employees
- `/employee_profile` - View employee details
- `/attendance_report` - Generate reports

#### Admin Commands
- `/admin_panel` - System administration
- `/add_points` - Award points to users
- `/create_reward` - Create new rewards

### Web Application

Access at `http://your-server-ip`

#### Key Features
- **Dashboard**: Real-time metrics and analytics
- **Tasks**: Enhanced Kanban board with:
  - Drag-and-drop functionality
  - Filtering and search
  - Detail modals with full task information
  - Multiple view modes (Board/List)
  - Density controls (Compact/Comfortable/Spacious)
- **Attendance**: Check-in/out with geolocation support
- **Leaves**: Self-service leave management
- **Payroll**: Salary slip generation and history
- **Reports**: Comprehensive analytics and exports

## 🛠️ Maintenance

### Daily Monitoring
```bash
# Check service status
sudo systemctl status hrbot-web hrbot-discord nginx

# Monitor memory usage (important for 1GB RAM)
free -h
htop

# View recent logs
sudo journalctl -u hrbot-web --since "1 hour ago"
sudo journalctl -u hrbot-discord --since "1 hour ago"
```

### Regular Updates
```bash
# Update application
cd /home/ubuntu/DiscordBot
git pull origin main
source venv/bin/activate
pip install -r requirements.txt
sudo systemctl restart hrbot-web hrbot-discord
```

### Database Backup
```bash
# Create backup
pg_dump -h localhost -U hrbot_user hrbot_db > backup_$(date +%Y%m%d).sql
```

## 🐛 Troubleshooting

### Common Issues

#### Services Not Starting
```bash
sudo systemctl status hrbot-web
sudo journalctl -u hrbot-web -f
sudo systemctl restart hrbot-web
```

#### Database Connection Issues
```bash
psql -h localhost -U hrbot_user -d hrbot_db
sudo systemctl status postgresql
```

#### Memory Issues (1GB RAM)
```bash
# Check memory usage
free -h

# Restart services to free memory
sudo systemctl restart hrbot-web hrbot-discord
```

#### Discord Bot Not Responding
```bash
sudo journalctl -u hrbot-discord -f
# Check bot token in .env file
```

### Performance Tips for 1GB RAM

1. **Monitor Memory Regularly**
```bash
   watch -n 30 free -h
   ```

2. **Consider SQLite for Testing**
   ```env
   DATABASE_URL=sqlite:///hrbot.db
   ```

3. **Restart Services Periodically**
```bash
   # Add to crontab for daily restart at 2 AM
   0 2 * * * systemctl restart hrbot-web hrbot-discord
   ```

## 📊 API Endpoints

### Authentication
- `GET /auth/discord` - Discord OAuth login
- `GET /auth/discord/callback` - OAuth callback
- `POST /logout` - Logout

### Tasks API
- `GET /api/tasks` - Get all tasks
- `POST /api/tasks` - Create task
- `PUT /api/tasks/{id}/status` - Update task status
- `POST /api/tasks/{id}/assign` - Assign task
- `DELETE /api/tasks/{id}` - Delete task

### Attendance API
- `POST /api/attendance/checkin` - Record check-in
- `POST /api/attendance/checkout` - Record check-out

### Notifications API
- `GET /api/notifications` - Get notifications
- `GET /api/notifications/unread-count` - Get unread count

## 🚀 Scaling Options

### For More Users (Upgrade Recommendations)

#### 2-4GB RAM (t3.small/medium)
- Use multiple Gunicorn workers: `-w 2` or `-w 3`
- Add Redis for caching

#### 8GB+ RAM (Production)
- Use `-w 4-8` workers
- Add load balancer
- Use managed database

### Hosting Alternatives

#### Cost-Effective Options
1. **DigitalOcean Droplet**: $6-12/month
2. **Linode**: $5-10/month
3. **Vultr**: $6/month
4. **Hetzner**: €4.15/month

## 🔐 Security Considerations

### Essential Security
```bash
# Firewall setup
sudo ufw allow ssh
sudo ufw allow http
sudo ufw allow https
sudo ufw enable
```

### Application Security
- Use strong secret keys
- Enable HTTPS (Let's Encrypt)
- Regular security updates
- Monitor access logs

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/name`)
3. Commit changes (`git commit -m 'Add feature'`)
4. Push to branch (`git push origin feature/name`)
5. Open Pull Request

## 📄 License

This project is licensed under the MIT License.

## 📞 Support

- **Issues**: Open GitHub issue for bugs
- **Feature Requests**: Open GitHub issue with enhancement label
- **Questions**: Use GitHub Discussions

---

**Made with ❤️ for modern workplace automation**

*This system is designed to grow with your organization while maintaining performance on minimal resources.*

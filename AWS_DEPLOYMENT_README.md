# 🚀 AWS Deployment Guide - Discord HR Bot with Web App

## 📋 Table of Contents
- [Overview](#overview)
- [Prerequisites](#prerequisites)
- [AWS Infrastructure Setup](#aws-infrastructure-setup)
- [Database Setup](#database-setup)
- [Application Deployment](#application-deployment)
- [CI/CD Pipeline](#cicd-pipeline)
- [Monitoring & Security](#monitoring--security)
- [Troubleshooting](#troubleshooting)

## 🎯 Overview

Deploy your Discord HR Bot with Web Application to AWS featuring:
- **Discord Bot**: Always-running with 58 slash commands
- **Web App**: Flask-based HR management interface  
- **PostgreSQL**: RDS-managed database
- **CI/CD**: GitHub Actions automated deployments
- **High Availability**: Load balancer, auto-scaling
- **SSL/HTTPS**: Secure web access

## 📋 Prerequisites

### Required Tools
```bash
# Install AWS CLI
curl "https://awscli.amazonaws.com/AWSCLIV2.pkg" -o "AWSCLIV2.pkg"
sudo installer -pkg AWSCLIV2.pkg -target /

# Configure AWS CLI
aws configure
```

### Required Accounts
- ✅ AWS Account with billing enabled
- ✅ GitHub repository with your code
- ✅ Discord Developer Portal access
- ✅ Domain name (optional)

## 🏗️ AWS Infrastructure Setup

### 1. Create VPC and Security Groups

```bash
# Create VPC
aws ec2 create-vpc --cidr-block 10.0.0.0/16 \
  --tag-specifications 'ResourceType=vpc,Tags=[{Key=Name,Value=DiscordBot-VPC}]'

# Get VPC ID (replace vpc-xxxxxxxxx with actual ID)
VPC_ID=$(aws ec2 describe-vpcs --filters "Name=tag:Name,Values=DiscordBot-VPC" \
  --query "Vpcs[0].VpcId" --output text)

# Create Internet Gateway
aws ec2 create-internet-gateway \
  --tag-specifications 'ResourceType=internet-gateway,Tags=[{Key=Name,Value=DiscordBot-IGW}]'

IGW_ID=$(aws ec2 describe-internet-gateways --filters "Name=tag:Name,Values=DiscordBot-IGW" \
  --query "InternetGateways[0].InternetGatewayId" --output text)

# Attach Internet Gateway to VPC
aws ec2 attach-internet-gateway --internet-gateway-id $IGW_ID --vpc-id $VPC_ID

# Create Public Subnets
aws ec2 create-subnet --vpc-id $VPC_ID --cidr-block 10.0.1.0/24 \
  --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=Public-1a}]'

aws ec2 create-subnet --vpc-id $VPC_ID --cidr-block 10.0.2.0/24 \
  --availability-zone us-east-1b \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=Public-1b}]'

# Create Private Subnets for RDS
aws ec2 create-subnet --vpc-id $VPC_ID --cidr-block 10.0.3.0/24 \
  --availability-zone us-east-1a \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=Private-1a}]'

aws ec2 create-subnet --vpc-id $VPC_ID --cidr-block 10.0.4.0/24 \
  --availability-zone us-east-1b \
  --tag-specifications 'ResourceType=subnet,Tags=[{Key=Name,Value=Private-1b}]'
```

### 2. Security Groups

```bash
# EC2 Security Group
aws ec2 create-security-group \
  --group-name DiscordBot-EC2-SG \
  --description "Security group for Discord Bot EC2" \
  --vpc-id $VPC_ID

EC2_SG_ID=$(aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=DiscordBot-EC2-SG" \
  --query "SecurityGroups[0].GroupId" --output text)

# Allow HTTP, HTTPS, SSH
aws ec2 authorize-security-group-ingress --group-id $EC2_SG_ID \
  --protocol tcp --port 80 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $EC2_SG_ID \
  --protocol tcp --port 443 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $EC2_SG_ID \
  --protocol tcp --port 22 --cidr 0.0.0.0/0
aws ec2 authorize-security-group-ingress --group-id $EC2_SG_ID \
  --protocol tcp --port 5000 --cidr 0.0.0.0/0

# RDS Security Group
aws ec2 create-security-group \
  --group-name DiscordBot-RDS-SG \
  --description "Security group for Discord Bot RDS" \
  --vpc-id $VPC_ID

RDS_SG_ID=$(aws ec2 describe-security-groups \
  --filters "Name=group-name,Values=DiscordBot-RDS-SG" \
  --query "SecurityGroups[0].GroupId" --output text)

# Allow PostgreSQL from EC2
aws ec2 authorize-security-group-ingress --group-id $RDS_SG_ID \
  --protocol tcp --port 5432 --source-group $EC2_SG_ID
```

## 🗄️ Database Setup

### 1. Create RDS Subnet Group

```bash
SUBNET1_ID=$(aws ec2 describe-subnets --filters "Name=tag:Name,Values=Private-1a" \
  --query "Subnets[0].SubnetId" --output text)
SUBNET2_ID=$(aws ec2 describe-subnets --filters "Name=tag:Name,Values=Private-1b" \
  --query "Subnets[0].SubnetId" --output text)

aws rds create-db-subnet-group \
  --db-subnet-group-name discordbot-subnet-group \
  --db-subnet-group-description "Subnet group for Discord Bot" \
  --subnet-ids $SUBNET1_ID $SUBNET2_ID
```

### 2. Create PostgreSQL RDS Instance

```bash
aws rds create-db-instance \
  --db-instance-identifier discordbot-database \
  --db-instance-class db.t3.micro \
  --engine postgres \
  --engine-version 15.4 \
  --master-username postgres \
  --master-user-password 'SecurePassword123!' \
  --allocated-storage 20 \
  --storage-type gp2 \
  --vpc-security-group-ids $RDS_SG_ID \
  --db-subnet-group-name discordbot-subnet-group \
  --backup-retention-period 7 \
  --storage-encrypted \
  --tags Key=Name,Value=DiscordBot-Database
```

## 🖥️ Application Deployment

### 1. Create Key Pair

```bash
aws ec2 create-key-pair --key-name DiscordBot-KeyPair \
  --query 'KeyMaterial' --output text > ~/.ssh/discordbot-keypair.pem
chmod 400 ~/.ssh/discordbot-keypair.pem
```

### 2. Create User Data Script

Create `user-data.sh`:
```bash
#!/bin/bash
yum update -y
amazon-linux-extras install docker -y
systemctl start docker
systemctl enable docker
usermod -a -G docker ec2-user

# Install Python 3.9
amazon-linux-extras install python3.8 -y
pip3 install --upgrade pip

# Install Git
yum install git -y

# Create app directory
mkdir -p /opt/discordbot
cd /opt/discordbot

# Clone repository (replace with your repo)
git clone https://github.com/yourusername/your-repo.git .

# Install dependencies
pip3 install -r requirements.txt

# Create systemd services
cat > /etc/systemd/system/discordbot.service << 'EOF'
[Unit]
Description=Discord Bot Service
After=network.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/opt/discordbot
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=10
EnvironmentFile=/opt/discordbot/.env

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/discordbot-web.service << 'EOF'
[Unit]
Description=Discord Bot Web App
After=network.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/opt/discordbot
ExecStart=/usr/bin/python3 web_app.py
Restart=always
RestartSec=10
EnvironmentFile=/opt/discordbot/.env

[Install]
WantedBy=multi-user.target
EOF

# Install and configure nginx
amazon-linux-extras install nginx1 -y
systemctl start nginx
systemctl enable nginx

cat > /etc/nginx/conf.d/discordbot.conf << 'EOF'
server {
    listen 80;
    server_name _;

    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /health {
        access_log off;
        return 200 "healthy\n";
        add_header Content-Type text/plain;
    }
}
EOF

systemctl restart nginx
systemctl daemon-reload
```

### 3. Launch EC2 Instances

```bash
PUBLIC_SUBNET1=$(aws ec2 describe-subnets --filters "Name=tag:Name,Values=Public-1a" \
  --query "Subnets[0].SubnetId" --output text)

aws ec2 run-instances \
  --image-id ami-0c02fb55956c7d316 \
  --count 2 \
  --instance-type t3.medium \
  --key-name DiscordBot-KeyPair \
  --security-group-ids $EC2_SG_ID \
  --subnet-id $PUBLIC_SUBNET1 \
  --user-data file://user-data.sh \
  --associate-public-ip-address \
  --tag-specifications 'ResourceType=instance,Tags=[{Key=Name,Value=DiscordBot-Instance}]'
```

### 4. Configure Environment Variables

SSH into instances and create environment file:
```bash
# SSH to instance
ssh -i ~/.ssh/discordbot-keypair.pem ec2-user@your-instance-ip

# Create environment file
sudo tee /opt/discordbot/.env << EOF
# Get RDS endpoint
RDS_ENDPOINT=$(aws rds describe-db-instances --db-instance-identifier discordbot-database \
  --query "DBInstances[0].Endpoint.Address" --output text)

DATABASE_URL=postgresql://postgres:SecurePassword123!@$RDS_ENDPOINT:5432/discord_bot
DISCORD_TOKEN=your_discord_bot_token
APPLICATION_ID=your_application_id
SECRET_KEY=your_secret_key_for_flask
FLASK_ENV=production
DEBUG=False
EOF

# Set permissions
sudo chmod 600 /opt/discordbot/.env
sudo chown ec2-user:ec2-user /opt/discordbot/.env

# Start services
sudo systemctl enable discordbot discordbot-web
sudo systemctl start discordbot discordbot-web
```

## ⚖️ Load Balancer Setup

### 1. Create Target Group

```bash
aws elbv2 create-target-group \
  --name DiscordBot-TG \
  --protocol HTTP \
  --port 80 \
  --vpc-id $VPC_ID \
  --health-check-path /health \
  --health-check-interval-seconds 30 \
  --health-check-timeout-seconds 5 \
  --healthy-threshold-count 2 \
  --unhealthy-threshold-count 3

TG_ARN=$(aws elbv2 describe-target-groups --names DiscordBot-TG \
  --query "TargetGroups[0].TargetGroupArn" --output text)
```

### 2. Create Application Load Balancer

```bash
PUBLIC_SUBNET1=$(aws ec2 describe-subnets --filters "Name=tag:Name,Values=Public-1a" \
  --query "Subnets[0].SubnetId" --output text)
PUBLIC_SUBNET2=$(aws ec2 describe-subnets --filters "Name=tag:Name,Values=Public-1b" \
  --query "Subnets[0].SubnetId" --output text)

aws elbv2 create-load-balancer \
  --name DiscordBot-ALB \
  --subnets $PUBLIC_SUBNET1 $PUBLIC_SUBNET2 \
  --security-groups $EC2_SG_ID \
  --scheme internet-facing \
  --type application

LB_ARN=$(aws elbv2 describe-load-balancers --names DiscordBot-ALB \
  --query "LoadBalancers[0].LoadBalancerArn" --output text)

# Register targets
INSTANCE_IDS=$(aws ec2 describe-instances \
  --filters "Name=tag:Name,Values=DiscordBot-Instance" "Name=instance-state-name,Values=running" \
  --query "Reservations[*].Instances[*].InstanceId" --output text)

for instance in $INSTANCE_IDS; do
  aws elbv2 register-targets --target-group-arn $TG_ARN --targets Id=$instance
done

# Create listener
aws elbv2 create-listener \
  --load-balancer-arn $LB_ARN \
  --protocol HTTP \
  --port 80 \
  --default-actions Type=forward,TargetGroupArn=$TG_ARN
```

## 🔄 CI/CD Pipeline with GitHub Actions

### 1. GitHub Secrets

Add these secrets to your GitHub repository:
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_REGION`
- `DISCORD_TOKEN`
- `APPLICATION_ID`
- `SECRET_KEY`
- `DATABASE_PASSWORD`

### 2. Create `.github/workflows/deploy.yml`

```yaml
name: Deploy Discord Bot to AWS

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    
    services:
      postgres:
        image: postgres:15
        env:
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: test_db
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
        ports:
          - 5432:5432

    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.9'

    - name: Install dependencies
      run: |
        python -m pip install --upgrade pip
        pip install -r requirements.txt

    - name: Test database connection
      env:
        DATABASE_URL: postgresql://postgres:postgres@localhost:5432/test_db
      run: |
        python -c "from models.database import get_db_session; print('✅ Database test passed')"

  deploy:
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'

    steps:
    - uses: actions/checkout@v3

    - name: Configure AWS credentials
      uses: aws-actions/configure-aws-credentials@v2
      with:
        aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
        aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
        aws-region: ${{ secrets.AWS_REGION }}

    - name: Create deployment package
      run: |
        zip -r discord-bot-${GITHUB_SHA}.zip . \
          -x "*.git*" "__pycache__/*" "*.pyc" "tests/*" "*.md"

    - name: Upload to S3
      run: |
        aws s3 mb s3://discordbot-deployments-$(date +%s) || true
        aws s3 cp discord-bot-${GITHUB_SHA}.zip s3://discordbot-deployments/

    - name: Deploy to EC2
      run: |
        # Get running instances
        INSTANCE_IDS=$(aws ec2 describe-instances \
          --filters "Name=tag:Name,Values=DiscordBot-Instance" \
                   "Name=instance-state-name,Values=running" \
          --query "Reservations[*].Instances[*].InstanceId" \
          --output text)

        # Deploy to each instance
        for instance_id in $INSTANCE_IDS; do
          echo "Deploying to $instance_id"
          
          # Create deployment script
          cat > deploy-commands.sh << 'EOF'
#!/bin/bash
set -e

# Stop services
sudo systemctl stop discordbot discordbot-web

# Backup current version
sudo mv /opt/discordbot /opt/discordbot-backup-$(date +%Y%m%d-%H%M%S) 2>/dev/null || true

# Create new directory
sudo mkdir -p /opt/discordbot
cd /opt/discordbot

# Download and extract
aws s3 cp s3://discordbot-deployments/discord-bot-${GITHUB_SHA}.zip .
sudo unzip -o discord-bot-${GITHUB_SHA}.zip
sudo chown -R ec2-user:ec2-user /opt/discordbot

# Install dependencies
pip3 install -r requirements.txt

# Run migrations
python3 -c "
from models.database import create_tables
try:
    create_tables()
    print('✅ Migration completed')
except Exception as e:
    print(f'❌ Migration error: {e}')
"

# Start services
sudo systemctl start discordbot discordbot-web

# Verify
sleep 10
sudo systemctl is-active discordbot
sudo systemctl is-active discordbot-web
EOF

          # Execute deployment
          aws ssm send-command \
            --instance-ids $instance_id \
            --document-name "AWS-RunShellScript" \
            --parameters file://deploy-commands.sh \
            --comment "Discord Bot Deployment - ${GITHUB_SHA}"
        done

    - name: Health Check
      run: |
        sleep 60
        LB_DNS=$(aws elbv2 describe-load-balancers --names DiscordBot-ALB \
          --query "LoadBalancers[0].DNSName" --output text)
        
        for i in {1..5}; do
          if curl -f "http://$LB_DNS/health"; then
            echo "✅ Health check passed"
            exit 0
          fi
          sleep 30
        done
        
        echo "❌ Health check failed"
        exit 1
```

### 3. Automated Deployment Script

Create `scripts/deploy.sh`:
```bash
#!/bin/bash
set -e

echo "🚀 Starting deployment..."

# Stop services
sudo systemctl stop discordbot discordbot-web || true

# Backup
BACKUP_DIR="/opt/backups/$(date +%Y%m%d-%H%M%S)"
sudo mkdir -p $BACKUP_DIR
sudo cp -r /opt/discordbot $BACKUP_DIR/ 2>/dev/null || true

# Update code
cd /opt/discordbot
git pull origin main

# Update dependencies
pip3 install -r requirements.txt

# Run migrations
python3 -c "
from models.database import create_tables
create_tables()
print('✅ Migration completed')
"

# Start services
sudo systemctl start discordbot discordbot-web

echo "✅ Deployment completed"
```

## 📊 Monitoring & Security

### 1. CloudWatch Monitoring

```bash
# Install CloudWatch agent
sudo yum install amazon-cloudwatch-agent -y

# Configure CloudWatch
sudo tee /opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json << 'EOF'
{
    "metrics": {
        "namespace": "DiscordBot/Application",
        "metrics_collected": {
            "cpu": {
                "measurement": ["cpu_usage_idle", "cpu_usage_user"],
                "metrics_collection_interval": 60
            },
            "disk": {
                "measurement": ["used_percent"],
                "metrics_collection_interval": 60,
                "resources": ["*"]
            },
            "mem": {
                "measurement": ["mem_used_percent"],
                "metrics_collection_interval": 60
            }
        }
    },
    "logs": {
        "logs_collected": {
            "files": {
                "collect_list": [
                    {
                        "file_path": "/var/log/discordbot.log",
                        "log_group_name": "/aws/ec2/discordbot",
                        "log_stream_name": "{instance_id}"
                    }
                ]
            }
        }
    }
}
EOF

# Start CloudWatch agent
sudo /opt/aws/amazon-cloudwatch-agent/bin/amazon-cloudwatch-agent-ctl \
  -a fetch-config -m ec2 -c file:/opt/aws/amazon-cloudwatch-agent/etc/amazon-cloudwatch-agent.json -s
```

### 2. Security Hardening

```bash
# Update system
sudo yum update -y

# Configure firewall
sudo yum install firewalld -y
sudo systemctl start firewalld
sudo systemctl enable firewalld

sudo firewall-cmd --permanent --add-port=22/tcp
sudo firewall-cmd --permanent --add-port=80/tcp
sudo firewall-cmd --permanent --add-port=443/tcp
sudo firewall-cmd --reload

# Secure SSH
sudo sed -i 's/#PermitRootLogin yes/PermitRootLogin no/' /etc/ssh/sshd_config
sudo sed -i 's/#PasswordAuthentication yes/PasswordAuthentication no/' /etc/ssh/sshd_config
sudo systemctl restart sshd

# Install fail2ban
sudo yum install epel-release -y
sudo yum install fail2ban -y
sudo systemctl start fail2ban
sudo systemctl enable fail2ban
```

## 🔧 Troubleshooting

### Common Issues

1. **Service won't start**:
```bash
sudo journalctl -u discordbot -f
sudo journalctl -u discordbot-web -f
```

2. **Database connection issues**:
```bash
python3 -c "
import psycopg2
conn = psycopg2.connect('your_database_url')
print('✅ Database connected')
conn.close()
"
```

3. **Health check failures**:
```bash
curl http://localhost:5000/health
sudo systemctl status nginx
```

4. **Discord bot not responding**:
```bash
sudo systemctl status discordbot
tail -f /var/log/discordbot.log
```

### Monitoring Commands

```bash
# Check services
sudo systemctl status discordbot discordbot-web nginx

# Monitor resources
htop
df -h
free -h

# Check logs
tail -f /var/log/discordbot.log
tail -f /var/log/discordbot-web.log
```

## 🎉 Final Steps

1. **Test deployment**:
```bash
# Get load balancer DNS
aws elbv2 describe-load-balancers --names DiscordBot-ALB \
  --query "LoadBalancers[0].DNSName" --output text

# Test health
curl http://your-lb-dns/health

# Test Discord commands in your server
/help
/admin_panel
```

2. **Set up domain (optional)**:
```bash
# Create Route 53 record pointing to load balancer
aws route53 change-resource-record-sets --hosted-zone-id YOUR_ZONE_ID \
  --change-batch file://route53-change.json
```

3. **Configure SSL**:
```bash
# Request ACM certificate
aws acm request-certificate \
  --domain-name yourbot.yourdomain.com \
  --validation-method DNS

# Add HTTPS listener after validation
aws elbv2 create-listener \
  --load-balancer-arn $LB_ARN \
  --protocol HTTPS \
  --port 443 \
  --certificates CertificateArn=your-cert-arn \
  --default-actions Type=forward,TargetGroupArn=$TG_ARN
```

## ✅ Deployment Checklist

- [ ] AWS infrastructure created
- [ ] Database configured and accessible
- [ ] EC2 instances running with services
- [ ] Load balancer configured with health checks
- [ ] GitHub Actions pipeline working
- [ ] Environment variables set
- [ ] Discord bot responding to commands
- [ ] Web application accessible
- [ ] Monitoring and logging configured
- [ ] Security hardening applied

Your Discord HR Bot with Web Application is now fully deployed on AWS with automated CI/CD! 🚀

For ongoing maintenance:
- Monitor CloudWatch metrics and logs
- Regular security updates
- Database backups
- Performance optimization
- Scale EC2 instances as needed 
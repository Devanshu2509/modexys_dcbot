import discord
import asyncio
import json
import logging
import os
from datetime import datetime
from dotenv import load_dotenv
from models.database import get_db_session

load_dotenv()
logger = logging.getLogger(__name__)

class DiscordMessagingService:
    def __init__(self):
        # Debug logging for environment variables
        load_dotenv()  # Ensure env is loaded
        self.bot_token = os.getenv('DISCORD_TOKEN')
        
        # Debug logging
        if not self.bot_token:
            logger.error("Discord bot token not found in environment variables")
            logger.debug("Available environment variables:")
            for key in os.environ.keys():
                if 'DISCORD' in key.upper():
                    logger.debug(f"  {key}: {'[SET]' if os.environ[key] else '[EMPTY]'}")
        else:
            logger.info("Discord bot token found and loaded")
            
        self.client = None
        self.running = False
    
    async def initialize(self):
        """Initialize Discord client"""
        if not self.bot_token:
            logger.error("Cannot initialize Discord client: DISCORD_TOKEN environment variable not set")
            logger.error("Please check your .env file and ensure DISCORD_TOKEN is properly configured")
            return False
        
        intents = discord.Intents.default()
        intents.message_content = True
        self.client = discord.Client(intents=intents)
        
        @self.client.event
        async def on_ready():
            logger.info(f'Discord messaging service connected as {self.client.user}')
        
        try:
            await self.client.login(self.bot_token)
            return True
        except Exception as e:
            logger.error(f"Failed to initialize Discord client: {e}")
            return False
    
    async def send_message_to_user(self, user_id, title, description, embed_data=None):
        """Send a direct message to a Discord user"""
        if not self.client:
            logger.error("Discord client not initialized")
            return False
        
        try:
            user = await self.client.fetch_user(int(user_id))
            if not user:
                logger.error(f"User {user_id} not found")
                return False
            
            if embed_data:
                # Create Discord embed from embed_data
                embed_dict = json.loads(embed_data) if isinstance(embed_data, str) else embed_data
                embed = discord.Embed(
                    title=embed_dict.get('title', title),
                    description=embed_dict.get('description', description),
                    color=embed_dict.get('color', 0x3498DB)
                )
                
                # Add fields if present
                for field in embed_dict.get('fields', []):
                    embed.add_field(
                        name=field.get('name', ''),
                        value=field.get('value', ''),
                        inline=field.get('inline', False)
                    )
                
                # Add footer if present
                if embed_dict.get('footer'):
                    embed.set_footer(text=embed_dict['footer'])
                
                # Add image if present
                if embed_dict.get('image'):
                    embed.set_image(url=embed_dict['image'])
                
                await user.send(embed=embed)
            else:
                # Send simple message
                embed = discord.Embed(
                    title=title,
                    description=description,
                    color=0x3498DB
                )
                embed.set_footer(text="Modexys HR Portal • Web Application")
                await user.send(embed=embed)
            
            logger.info(f"Message sent successfully to user {user_id}")
            return True
            
        except discord.Forbidden:
            logger.warning(f"Cannot send DM to user {user_id} - DMs disabled")
            return False
        except Exception as e:
            logger.error(f"Error sending message to user {user_id}: {e}")
            return False
    
    async def process_message_queue(self):
        """Process pending Discord messages"""
        session = get_db_session()
        try:
            from models.database import DiscordMessage
            
            # Get pending messages
            pending_messages = session.query(DiscordMessage).filter_by(sent=False).filter(
                DiscordMessage.retry_count < DiscordMessage.max_retries
            ).order_by(DiscordMessage.created_at).limit(10).all()
            
            for message in pending_messages:
                success = await self.send_message_to_user(
                    message.user_id,
                    message.title,
                    message.description,
                    message.embed_data
                )
                
                if success:
                    message.sent = True
                    message.sent_at = datetime.utcnow()
                    logger.info(f"Successfully sent message {message.id} to user {message.user_id}")
                else:
                    message.retry_count += 1
                    if message.retry_count >= message.max_retries:
                        message.error_message = "Max retries exceeded"
                        logger.warning(f"Message {message.id} failed after {message.max_retries} retries")
                
                session.commit()
            
            if pending_messages:
                logger.info(f"Processed {len(pending_messages)} Discord messages")
                
        except Exception as e:
            logger.error(f"Error processing message queue: {e}")
        finally:
            session.close()
    
    async def start_background_service(self):
        """Start the background Discord messaging service"""
        if not await self.initialize():
            return
        
        self.running = True
        
        # Start Discord client in background
        asyncio.create_task(self.client.start(self.bot_token))
        
        # Process message queue every 30 seconds
        while self.running:
            try:
                await asyncio.sleep(30)
                if self.client.is_ready():
                    await self.process_message_queue()
            except Exception as e:
                logger.error(f"Error in background service: {e}")
                await asyncio.sleep(60)  # Wait longer on error
    
    def stop(self):
        """Stop the Discord messaging service"""
        self.running = False
        if self.client:
            asyncio.create_task(self.client.close())

# Global instance
discord_messaging_service = DiscordMessagingService()

def send_discord_notification(user_id, message_type, title, description, embed_data=None, priority='normal'):
    """Queue a Discord notification to be sent"""
    session = get_db_session()
    try:
        from models.database import DiscordMessage
        import json
        
        # Convert embed_data to JSON string if it's a dict
        embed_data_str = None
        if embed_data:
            if isinstance(embed_data, dict):
                embed_data_str = json.dumps(embed_data)
            else:
                embed_data_str = str(embed_data)
        
        # Create new Discord message
        discord_message = DiscordMessage(
            user_id=str(user_id),
            message_type=message_type,
            title=title,
            description=description,
            embed_data=embed_data_str,
            priority=priority
        )
        
        session.add(discord_message)
        session.commit()
        
        logger.info(f"Queued Discord message {discord_message.id} for user {user_id}: {title}")
        return discord_message.id
        
    except Exception as e:
        logger.error(f"Error queuing Discord message: {e}")
        session.rollback()
        return None
    finally:
        session.close()

# Common notification templates
def send_task_assignment_notification(user_id, task_title, task_description, deadline, priority='medium'):
    """Send task assignment notification"""
    embed_data = {
        'title': f'📋 New Task Assigned: {task_title}',
        'description': f'You have been assigned a new task via the HR Portal.',
        'color': 0x3498DB,
        'fields': [
            {
                'name': '📝 Task Details',
                'value': f'**Title:** {task_title}\n**Priority:** {priority.title()}\n**Deadline:** {deadline}',
                'inline': False
            },
            {
                'name': '📋 Description',
                'value': task_description[:500] + ('...' if len(task_description) > 500 else ''),
                'inline': False
            },
            {
                'name': '🚀 Action Required',
                'value': 'Please check the HR Portal to view and manage your tasks.',
                'inline': False
            }
        ],
        'footer': 'Modexys HR Portal • Task Management'
    }
    
    return send_discord_notification(
        user_id, 'task_assigned', 
        f'New Task Assigned: {task_title}',
        'You have been assigned a new task via the HR Portal.',
        embed_data, 'high'
    )

def send_leave_status_notification(user_id, leave_type, status, start_date, end_date, admin_comments=None):
    """Send leave request status notification"""
    status_colors = {
        'approved': 0x27AE60,  # Green
        'rejected': 0xE74C3C,  # Red
        'pending': 0xF39C12    # Orange
    }
    
    embed_data = {
        'title': f'📅 Leave Request {status.title()}',
        'description': f'Your leave request has been {status}.',
        'color': status_colors.get(status, 0x3498DB),
        'fields': [
            {
                'name': '📋 Leave Details',
                'value': f'**Type:** {leave_type}\n**From:** {start_date}\n**To:** {end_date}',
                'inline': False
            }
        ],
        'footer': 'Modexys HR Portal • Leave Management'
    }
    
    if admin_comments:
        embed_data['fields'].append({
            'name': '💬 Admin Comments',
            'value': admin_comments,
            'inline': False
        })
    
    return send_discord_notification(
        user_id, 'leave_status', 
        f'Leave Request {status.title()}',
        f'Your leave request has been {status}.',
        embed_data, 'high'
    )

def send_general_notification(user_id, title, message, notification_type='general'):
    """Send a general notification"""
    embed_data = {
        'title': f'🔔 {title}',
        'description': message,
        'color': 0x3498DB,
        'footer': 'Modexys HR Portal'
    }
    
    return send_discord_notification(
        user_id, notification_type, title, message, embed_data
    ) 

async def notify_settings_update(message: str):
    """Notify Discord bot that settings have been updated"""
    try:
        import discord
        import asyncio
        from datetime import datetime
        
        # This function can be called to trigger a settings reload
        # For now, we'll just log it - in a production environment, 
        # you might use Redis, database signals, or file watchers
        logger.info(f"Settings update notification: {message}")
        
        # If you have a shared cache or message queue, you could:
        # - Set a flag in Redis/database that the bot checks periodically
        # - Use a file-based signal that the bot monitors
        # - Send a webhook to the bot service
        
        # For simplicity, we'll create a simple flag file
        import os
        flag_file = 'settings_reload_required.flag'
        with open(flag_file, 'w') as f:
            f.write(f"{datetime.now().isoformat()}: {message}")
        
        logger.info("Created settings reload flag file for Discord bot")
        
    except Exception as e:
        logger.error(f"Error notifying Discord bot of settings update: {e}")

def notify_settings_update(message: str):
    """Synchronous wrapper for settings update notification"""
    try:
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(notify_settings_update_async(message))
        loop.close()
    except Exception as e:
        logger.warning(f"Could not notify Discord bot of settings update: {e}")

async def notify_settings_update_async(message: str):
    """Async version of settings update notification"""
    try:
        from datetime import datetime
        import os
        
        logger.info(f"Settings update notification: {message}")
        
        # Create a simple flag file that the Discord bot can monitor
        flag_file = 'settings_reload_required.flag'
        with open(flag_file, 'w') as f:
            f.write(f"{datetime.now().isoformat()}: {message}")
        
        logger.info("Created settings reload flag file for Discord bot")
        
    except Exception as e:
        logger.error(f"Error notifying Discord bot of settings update: {e}") 
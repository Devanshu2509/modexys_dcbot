import os
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv
from datetime import datetime
import logging
import json
from pathlib import Path
from models.database import get_db_session, InteractionLog
from utils.timezone import get_ist_now, convert_to_ist, format_ist_time
from discord.ext import tasks


logging.Formatter.converter = lambda *args: get_ist_now().timetuple()
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

load_dotenv()

# Bot configuration
class CustomBot(commands.Bot):
    def __init__(self):
        # Enable all intents
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.reactions = True
        intents.guilds = True
        intents.messages = True
        intents.presences = True
        intents.dm_messages = True
        
        # Initialize with no prefix to disable text commands
        super().__init__(
            command_prefix=None,  # Disable prefix commands
            intents=intents,
            application_id=os.getenv('APPLICATION_ID'),
            case_insensitive=True
        )
        
        # Disable the default help command
        self.help_command = None
        
        # Add interaction check for disabled commands
        self.tree.interaction_check = self.global_interaction_check
        
    async def setup_hook(self):
        
        try:
            
            logger.info("Clearing old commands...")
            self.tree.clear_commands(guild=None)
            
            for guild in self.guilds:
                self.tree.clear_commands(guild=guild)
            
            logger.info("Cleared all existing commands")
            
            #load all cogs (this adds commands to the tree)
            await self.load_extensions()
            
            # Sync slash commands with Discord
            logger.info("Starting slash command sync...")
            try:
                # Sync globally
                synced = await self.tree.sync()
                logger.info(f"Synced {len(synced)} commands globally")
                
               
                logger.info(f"Registered commands: {[cmd.name for cmd in synced]}")
                
            except Exception as e:
                logger.error(f"Error syncing slash commands: {e}")
            
        except Exception as e:
            logger.error(f"Error in setup: {e}")

    def load_bot_config(self):
        """Load bot configuration"""
        try:
            if os.path.exists("config/bot_config.json"):
                with open("config/bot_config.json", 'r') as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Error loading bot config: {e}")
        return {"disabled_cogs": [], "disabled_commands": []}

    async def load_extensions(self):
        config = self.load_bot_config()
        disabled_cogs = config.get("disabled_cogs", [])
        
        cog_files = ['admin_control', 'attendance', 'celebrations', 'error_handler', 'gamification', 'leave_management', 'payroll', 'project_tracker', 'task_manager', 'help_system', 'welcome', 'employee_management', 'treats', 'bug_reporting']
        loaded_count = 0
        
        for cog_name in cog_files:
            # Skip disabled cogs (except admin_control which should always load)
            if cog_name in disabled_cogs and cog_name != 'admin_control':
                logger.info(f'⏸️ Skipped {cog_name} (disabled)')
                continue
                
            try:
                await self.load_extension(f'cogs.{cog_name}')
                logger.info(f'✅ Loaded {cog_name}')
                loaded_count += 1
            except Exception as e:
                logger.error(f'❌ Failed to load {cog_name}: {e}')
        
        logger.info(f'📦 Loaded {loaded_count}/{len([c for c in cog_files if c not in disabled_cogs or c == "admin_control"])} cogs successfully')

    async def global_interaction_check(self, interaction: discord.Interaction) -> bool:
        """Global check for all interactions to prevent disabled commands from running"""
        if interaction.type != discord.InteractionType.application_command:
            return True
            
        command_name = interaction.command.name if interaction.command else None
        if not command_name:
            return True
            
        # Load current config
        config = self.load_bot_config()
        disabled_commands = config.get("disabled_commands", [])
        
        # Allow admin commands to always work
        admin_commands = ['admin_panel', 'cog_status', 'cog_enable', 'cog_disable', 'command_status', 'command_enable', 'command_disable', 'add_admin', 'remove_admin', 'reload_cog', 'interaction_logs', 'user_activity']
        if command_name in admin_commands:
            return True
            
        # Check if command is disabled
        if command_name in disabled_commands:
            try:
                # Log the blocked interaction
                await self.log_interaction(
                    interaction_type="slash_command",
                    user=interaction.user,
                    channel=interaction.channel,
                    guild=interaction.guild,
                    command_name=command_name,
                    status="blocked",
                    error_message="Command is disabled"
                )
                
                embed = discord.Embed(
                    title="⛔ Command Disabled",
                    description=f"The command `/{command_name}` has been temporarily disabled by an administrator.",
                    color=discord.Color.red()
                )
                embed.set_footer(text="Contact an admin if you believe this is an error.")
                await interaction.response.send_message(embed=embed, ephemeral=True)
            except:
                pass  # In case response fails
            return False
            
        return True

    async def log_interaction(self, interaction_type, user, channel, guild, command_name=None, content=None, status="success", error_message=None):
       
        try:
            session = get_db_session()
            log_entry = InteractionLog(
                user_id=str(user.id),
                user_name=str(user),
                interaction_type=interaction_type,
                command_name=command_name,
                content=content,
                channel_id=str(channel.id) if channel else None,
                channel_name=str(channel) if channel else None,
                guild_id=str(guild.id) if guild else None,
                guild_name=str(guild) if guild else None,
                status=status,
                error_message=error_message,
                timestamp=get_ist_now()  
            )
            session.add(log_entry)
            session.commit()
        except Exception as e:
            logger.error(f"Failed to log interaction: {e}")
        finally:
            session.close()

    async def on_ready(self):
        
        logger.info(f'Logged in as {self.user.name} (ID: {self.user.id})')
        logger.info(f'Using discord.py version: {discord.__version__}')
        logger.info(f'Connected to {len(self.guilds)} guilds:')
        for guild in self.guilds:
            logger.info(f'- {guild.name} (ID: {guild.id})')
        logger.info(f'Slash commands registered: {[cmd.name for cmd in self.tree.get_commands()]}')
        logger.info('------')
        
        # Start settings monitoring task now that bot is ready
        if not monitor_settings_changes.is_running():
            monitor_settings_changes.start()
            logger.info("Settings monitoring task started")

        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.watching,
                name="Use / for commands"
            )
        )

    async def on_interaction(self, interaction: discord.Interaction):
        """Log all interactions to database"""
        try:
            if interaction.type == discord.InteractionType.application_command:
                command_name = interaction.command.name if interaction.command else "unknown"
                
                # Get command options/parameters as content
                content = None
                if hasattr(interaction, 'data') and 'options' in interaction.data:
                    options = []
                    for option in interaction.data['options']:
                        options.append(f"{option['name']}: {option.get('value', 'N/A')}")
                    content = ", ".join(options) if options else None
                
                # Log the interaction
                await self.log_interaction(
                    interaction_type="slash_command",
                    user=interaction.user,
                    channel=interaction.channel,
                    guild=interaction.guild,
                    command_name=command_name,
                    content=content,
                    status="success"
                )
                
        except Exception as e:
            logger.error(f"Error logging interaction: {e}")

    async def on_message(self, message):
     
        # Only process messages for logging purposes
        if message.author == self.user:
            return
            
        if self.user in message.mentions:
            await self.log_interaction(
                interaction_type="mention",
                user=message.author,
                channel=message.channel,
                guild=message.guild,
                content=message.content
            )
            

        if message.content.startswith('!'):
            try:
                hint_embed = discord.Embed(
                    title="✨ Slash Commands Only",
                    description="This bot now uses Discord's slash commands!\n"
                              "Type `/` to see all available commands.",
                    color=discord.Color.blue()
                )
                hint_embed.set_footer(text="This message will disappear in 10 seconds")
                hint_msg = await message.channel.send(embed=hint_embed)
                await hint_msg.delete(delay=10)
            except:
                pass

# Background task to monitor settings changes
@tasks.loop(seconds=30)  # Check every 30 seconds
async def monitor_settings_changes():
    """Monitor for settings file changes and reload if needed"""
    try:
        import os
        flag_file = 'settings_reload_required.flag'
        
        if os.path.exists(flag_file):
            # Settings have been updated, reload them
            logger.info("Settings change detected, reloading gamification settings...")
            
            # Get the gamification cog and reload its settings
            gamification_cog = bot.get_cog('GamificationSystem')
            if gamification_cog:
                gamification_cog.reload_settings()
                logger.info("Gamification settings reloaded successfully")
            
            # Remove the flag file
            os.remove(flag_file)
            logger.info("Settings reload flag file removed")
            
    except Exception as e:
        logger.error(f"Error monitoring settings changes: {e}")

@monitor_settings_changes.before_loop
async def before_monitor_settings():
    """Wait for bot to be ready before starting settings monitor"""
    await bot.wait_until_ready()

def main():
    #bot instance
    global bot
    bot = CustomBot()
    
    # Run the bot (settings monitoring task will start when bot is ready)
    token = os.getenv('DISCORD_TOKEN')
    app_id = os.getenv('APPLICATION_ID')
    
    if not token:
        raise ValueError("No token found in environment variables")
    if not app_id:
        raise ValueError("No application ID found in environment variables")
    
    bot.run(token)

if __name__ == '__main__':
    main() 
import discord
from discord import app_commands
from discord.ext import commands
import json
import os
import logging
from typing import Optional, List
from datetime import datetime, timedelta
from models.database import get_db_session, InteractionLog
from sqlalchemy import func, desc

logger = logging.getLogger(__name__)

class AdminControl(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.config_file = "config/bot_config.json"
        self.config = self.load_config()
        
        # Ensure config directory exists
        os.makedirs("config", exist_ok=True)
        
        # Initialize default config if needed
        if not self.config:
            self.config = {
                "disabled_cogs": [],
                "disabled_commands": [],
                "admin_users": [],
                "admin_roles": ["Admin", "Administrator", "Owner", "Bot Admin"]
            }
            self.save_config()

    def load_config(self):
        """Load configuration from JSON file"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r') as f:
                    return json.load(f)
        except Exception as e:
            logger.error(f"Error loading config: {e}")
        return {}

    def save_config(self):
        """Save configuration to JSON file"""
        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=4)
        except Exception as e:
            logger.error(f"Error saving config: {e}")

    def is_admin(self, user: discord.Member) -> bool:
        """Check if user has admin permissions"""
        # Check if user ID is in admin list
        if str(user.id) in self.config.get("admin_users", []):
            return True
        
        # Check if user has admin roles
        user_roles = [role.name for role in user.roles]
        admin_roles = self.config.get("admin_roles", [])
        if any(role in admin_roles for role in user_roles):
            return True
        
        # Check Discord permissions
        if user.guild_permissions.administrator:
            return True
            
        return False

    async def check_command_enabled(self, command_name: str) -> bool:
        """Check if a command is enabled"""
        return command_name not in self.config.get("disabled_commands", [])

    @app_commands.command(name="admin_panel", description="Show admin control panel")
    async def admin_panel(self, interaction: discord.Interaction):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            embed = discord.Embed(
                title="🛡️ Bot Admin Control Panel",
                description="Manage bot cogs and commands",
                color=discord.Color.red()
            )

            # Get current cog status
            all_cogs = list(self.bot.cogs.keys())
            disabled_cogs = self.config.get("disabled_cogs", [])
            enabled_cogs = [cog for cog in all_cogs if cog not in disabled_cogs]

            embed.add_field(
                name="📊 Cog Status",
                value=f"**Enabled:** {len(enabled_cogs)}\n**Disabled:** {len(disabled_cogs)}\n**Total:** {len(all_cogs)}",
                inline=True
            )

            # Get command status
            all_commands = [cmd.name for cmd in self.bot.tree.get_commands()]
            disabled_commands = self.config.get("disabled_commands", [])
            enabled_commands = [cmd for cmd in all_commands if cmd not in disabled_commands]

            embed.add_field(
                name="⚙️ Command Status",
                value=f"**Enabled:** {len(enabled_commands)}\n**Disabled:** {len(disabled_commands)}\n**Total:** {len(all_commands)}",
                inline=True
            )

            embed.add_field(
                name="👥 Admin Users",
                value=f"**Count:** {len(self.config.get('admin_users', []))}",
                inline=True
            )

            embed.add_field(
                name="🔧 Available Commands",
                value="`/cog_status` - View cog status\n"
                      "`/cog_enable` - Enable a cog\n"
                      "`/cog_disable` - Disable a cog\n"
                      "`/command_status` - View command status\n"
                      "`/command_enable` - Enable a command\n"
                      "`/command_disable` - Disable a command\n"
                      "`/add_admin` - Add admin user\n"
                      "`/remove_admin` - Remove admin user\n"
                      "`/reload_cog` - Reload a cog\n"
                      "`/interaction_logs` - View interaction statistics\n"
                      "`/user_activity` - View user activity stats",
                inline=False
            )

            embed.set_footer(text="Use the commands above to manage the bot • Admin access required")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in admin_panel command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="cog_status", description="View status of all cogs")
    async def show_cog_status(self, interaction: discord.Interaction):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            embed = discord.Embed(
                title="📊 Cog Status Overview",
                color=discord.Color.blue()
            )

            all_cogs = list(self.bot.cogs.keys())
            disabled_cogs = self.config.get("disabled_cogs", [])

            enabled_list = []
            disabled_list = []

            for cog_name in sorted(all_cogs):
                if cog_name in disabled_cogs:
                    disabled_list.append(f"❌ {cog_name}")
                else:
                    enabled_list.append(f"✅ {cog_name}")

            if enabled_list:
                embed.add_field(
                    name="🟢 Enabled Cogs",
                    value="\n".join(enabled_list) if len("\n".join(enabled_list)) <= 1024 else "\n".join(enabled_list[:20]) + "\n... (truncated)",
                    inline=False
                )

            if disabled_list:
                embed.add_field(
                    name="🔴 Disabled Cogs",
                    value="\n".join(disabled_list) if len("\n".join(disabled_list)) <= 1024 else "\n".join(disabled_list[:20]) + "\n... (truncated)",
                    inline=False
                )

            if not enabled_list and not disabled_list:
                embed.description = "No cogs found."

            embed.set_footer(text=f"Total: {len(all_cogs)} cogs • {len(enabled_list)} enabled • {len(disabled_list)} disabled")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in cog_status command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="cog_disable", description="Disable a cog")
    @app_commands.describe(cog_name="Name of the cog to disable")
    async def disable_cog_cmd(self, interaction: discord.Interaction, cog_name: str):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            # Prevent disabling admin control
            if cog_name.lower() in ['admincontrol', 'admin_control']:
                await interaction.response.send_message("❌ Cannot disable the admin control cog.", ephemeral=True)
                return

            # Check if cog exists
            if cog_name not in self.bot.cogs:
                available_cogs = ", ".join(self.bot.cogs.keys())
                await interaction.response.send_message(f"❌ Cog '{cog_name}' not found.\n\n**Available cogs:** {available_cogs}", ephemeral=True)
                return

            # Check if already disabled
            if cog_name in self.config.get("disabled_cogs", []):
                await interaction.response.send_message(f"ℹ️ Cog '{cog_name}' is already disabled.", ephemeral=True)
                return

            # Disable the cog
            self.config.setdefault("disabled_cogs", []).append(cog_name)
            self.save_config()

            # Unload the cog
            try:
                await self.bot.unload_extension(f'cogs.{cog_name.lower()}')
                await self.bot.tree.sync()  # Sync to remove commands
            except Exception as e:
                logger.warning(f"Could not unload cog {cog_name}: {e}")

            embed = discord.Embed(
                title="✅ Cog Disabled",
                description=f"Successfully disabled cog: **{cog_name}**",
                color=discord.Color.orange()
            )
            embed.set_footer(text="The cog has been unloaded and its commands removed.")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in cog_disable command: {e}")
            await interaction.response.send_message("❌ An error occurred while disabling the cog.", ephemeral=True)

    @app_commands.command(name="cog_enable", description="Enable a cog")
    @app_commands.describe(cog_name="Name of the cog to enable")
    async def enable_cog_cmd(self, interaction: discord.Interaction, cog_name: str):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            # Check if cog is in disabled list
            disabled_cogs = self.config.get("disabled_cogs", [])
            if cog_name not in disabled_cogs:
                await interaction.response.send_message(f"ℹ️ Cog '{cog_name}' is not disabled.", ephemeral=True)
                return

            # Enable the cog
            self.config["disabled_cogs"].remove(cog_name)
            self.save_config()

            # Load the cog
            try:
                await self.bot.load_extension(f'cogs.{cog_name.lower()}')
                await self.bot.tree.sync()  # Sync to add commands
                
                embed = discord.Embed(
                    title="✅ Cog Enabled",
                    description=f"Successfully enabled cog: **{cog_name}**",
                    color=discord.Color.green()
                )
                embed.set_footer(text="The cog has been loaded and its commands are now available.")
                
            except Exception as e:
                # Re-add to disabled list if loading failed
                self.config.setdefault("disabled_cogs", []).append(cog_name)
                self.save_config()
                
                embed = discord.Embed(
                    title="❌ Failed to Enable Cog",
                    description=f"Could not load cog: **{cog_name}**\n\nError: {str(e)[:200]}...",
                    color=discord.Color.red()
                )

            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in cog_enable command: {e}")
            await interaction.response.send_message("❌ An error occurred while enabling the cog.", ephemeral=True)

    @app_commands.command(name="command_status", description="View status of all commands")
    async def command_status(self, interaction: discord.Interaction):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            embed = discord.Embed(
                title="⚙️ Command Status Overview",
                color=discord.Color.blue()
            )

            all_commands = [cmd.name for cmd in self.bot.tree.get_commands()]
            disabled_commands = self.config.get("disabled_commands", [])

            enabled_list = []
            disabled_list = []

            for cmd_name in sorted(all_commands):
                if cmd_name in disabled_commands:
                    disabled_list.append(f"❌ {cmd_name}")
                else:
                    enabled_list.append(f"✅ {cmd_name}")

            if enabled_list:
                # Split into chunks if too long
                enabled_text = "\n".join(enabled_list)
                if len(enabled_text) > 1024:
                    enabled_text = "\n".join(enabled_list[:15]) + f"\n... and {len(enabled_list) - 15} more"
                
                embed.add_field(
                    name="🟢 Enabled Commands",
                    value=enabled_text,
                    inline=False
                )

            if disabled_list:
                disabled_text = "\n".join(disabled_list)
                if len(disabled_text) > 1024:
                    disabled_text = "\n".join(disabled_list[:15]) + f"\n... and {len(disabled_list) - 15} more"
                
                embed.add_field(
                    name="🔴 Disabled Commands",
                    value=disabled_text,
                    inline=False
                )

            if not enabled_list and not disabled_list:
                embed.description = "No commands found."

            embed.set_footer(text=f"Total: {len(all_commands)} commands • {len(enabled_list)} enabled • {len(disabled_list)} disabled")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in command_status command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="command_disable", description="Disable a specific command")
    @app_commands.describe(command_name="Name of the command to disable")
    async def command_disable(self, interaction: discord.Interaction, command_name: str):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            # Prevent disabling admin commands
            admin_commands = ['admin_panel', 'cog_status', 'cog_enable', 'cog_disable', 'command_status', 'command_enable', 'command_disable', 'add_admin', 'remove_admin', 'reload_cog']
            if command_name in admin_commands:
                await interaction.response.send_message("❌ Cannot disable admin control commands.", ephemeral=True)
                return

            # Check if command exists
            all_commands = [cmd.name for cmd in self.bot.tree.get_commands()]
            if command_name not in all_commands:
                await interaction.response.send_message(f"❌ Command '{command_name}' not found.\n\n**Available commands:** {', '.join(all_commands[:10])}{'...' if len(all_commands) > 10 else ''}", ephemeral=True)
                return

            # Check if already disabled
            if command_name in self.config.get("disabled_commands", []):
                await interaction.response.send_message(f"ℹ️ Command '{command_name}' is already disabled.", ephemeral=True)
                return

            # Disable the command
            self.config.setdefault("disabled_commands", []).append(command_name)
            self.save_config()

            embed = discord.Embed(
                title="✅ Command Disabled",
                description=f"Successfully disabled command: **/{command_name}**",
                color=discord.Color.orange()
            )
            embed.set_footer(text="The command will not respond to user interactions.")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in command_disable command: {e}")
            await interaction.response.send_message("❌ An error occurred while disabling the command.", ephemeral=True)

    @app_commands.command(name="command_enable", description="Enable a specific command")
    @app_commands.describe(command_name="Name of the command to enable")
    async def command_enable(self, interaction: discord.Interaction, command_name: str):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            # Check if command is in disabled list
            disabled_commands = self.config.get("disabled_commands", [])
            if command_name not in disabled_commands:
                await interaction.response.send_message(f"ℹ️ Command '{command_name}' is not disabled.", ephemeral=True)
                return

            # Enable the command
            self.config["disabled_commands"].remove(command_name)
            self.save_config()

            embed = discord.Embed(
                title="✅ Command Enabled",
                description=f"Successfully enabled command: **/{command_name}**",
                color=discord.Color.green()
            )
            embed.set_footer(text="The command is now available for use.")
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in command_enable command: {e}")
            await interaction.response.send_message("❌ An error occurred while enabling the command.", ephemeral=True)

    @app_commands.command(name="add_admin", description="Add a user as bot admin")
    @app_commands.describe(user="User to add as admin")
    async def add_admin(self, interaction: discord.Interaction, user: discord.Member):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            user_id = str(user.id)
            admin_users = self.config.get("admin_users", [])

            if user_id in admin_users:
                await interaction.response.send_message(f"ℹ️ {user.display_name} is already a bot admin.", ephemeral=True)
                return

            self.config.setdefault("admin_users", []).append(user_id)
            self.save_config()

            embed = discord.Embed(
                title="✅ Admin Added",
                description=f"Successfully added **{user.display_name}** as a bot admin.",
                color=discord.Color.green()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in add_admin command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="remove_admin", description="Remove a user from bot admins")
    @app_commands.describe(user="User to remove from admins")
    async def remove_admin(self, interaction: discord.Interaction, user: discord.Member):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            user_id = str(user.id)
            admin_users = self.config.get("admin_users", [])

            if user_id not in admin_users:
                await interaction.response.send_message(f"ℹ️ {user.display_name} is not a bot admin.", ephemeral=True)
                return

            self.config["admin_users"].remove(user_id)
            self.save_config()

            embed = discord.Embed(
                title="✅ Admin Removed",
                description=f"Successfully removed **{user.display_name}** from bot admins.",
                color=discord.Color.orange()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in remove_admin command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="reload_cog", description="Reload a specific cog")
    @app_commands.describe(cog_name="Name of the cog to reload")
    async def reload_cog(self, interaction: discord.Interaction, cog_name: str):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            try:
                await self.bot.reload_extension(f'cogs.{cog_name.lower()}')
                await self.bot.tree.sync()
                
                embed = discord.Embed(
                    title="✅ Cog Reloaded",
                    description=f"Successfully reloaded cog: **{cog_name}**",
                    color=discord.Color.green()
                )
                
            except Exception as e:
                embed = discord.Embed(
                    title="❌ Reload Failed",
                    description=f"Failed to reload cog: **{cog_name}**\n\nError: {str(e)[:200]}...",
                    color=discord.Color.red()
                )

            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in reload_cog command: {e}")
            await interaction.response.send_message("❌ An error occurred.", ephemeral=True)

    @app_commands.command(name="interaction_logs", description="View interaction statistics and logs")
    @app_commands.describe(hours="Number of hours to look back (default: 24)")
    async def interaction_logs(self, interaction: discord.Interaction, hours: int = 24):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            session = get_db_session()
            
            # Calculate time range
            time_ago = datetime.utcnow() - timedelta(hours=hours)
            
            try:
                # Get total interactions
                total_interactions = session.query(InteractionLog).filter(
                    InteractionLog.timestamp >= time_ago
                ).count()
                
                # Get interactions by type
                type_stats = session.query(
                    InteractionLog.interaction_type,
                    func.count(InteractionLog.id).label('count')
                ).filter(
                    InteractionLog.timestamp >= time_ago
                ).group_by(InteractionLog.interaction_type).all()
                
                # Get most used commands
                command_stats = session.query(
                    InteractionLog.command_name,
                    func.count(InteractionLog.id).label('count')
                ).filter(
                    InteractionLog.timestamp >= time_ago,
                    InteractionLog.command_name.isnot(None)
                ).group_by(InteractionLog.command_name).order_by(desc('count')).limit(10).all()
                
                # Get most active users
                user_stats = session.query(
                    InteractionLog.user_name,
                    func.count(InteractionLog.id).label('count')
                ).filter(
                    InteractionLog.timestamp >= time_ago
                ).group_by(InteractionLog.user_name).order_by(desc('count')).limit(10).all()
                
                # Get status breakdown
                status_stats = session.query(
                    InteractionLog.status,
                    func.count(InteractionLog.id).label('count')
                ).filter(
                    InteractionLog.timestamp >= time_ago
                ).group_by(InteractionLog.status).all()
                
                embed = discord.Embed(
                    title="📊 Interaction Statistics",
                    description=f"Statistics for the last {hours} hours",
                    color=discord.Color.blue()
                )
                
                embed.add_field(
                    name="📈 Total Interactions",
                    value=f"**{total_interactions}** interactions",
                    inline=True
                )
                
                # Interaction types
                if type_stats:
                    type_text = "\n".join([f"**{t[0]}:** {t[1]}" for t in type_stats])
                    embed.add_field(
                        name="📋 By Type",
                        value=type_text,
                        inline=True
                    )
                
                # Status breakdown
                if status_stats:
                    status_text = "\n".join([f"**{s[0]}:** {s[1]}" for s in status_stats])
                    embed.add_field(
                        name="⚡ Status",
                        value=status_text,
                        inline=True
                    )
                
                # Top commands
                if command_stats:
                    cmd_text = "\n".join([f"**/{cmd[0]}:** {cmd[1]} uses" for cmd in command_stats[:5]])
                    embed.add_field(
                        name="🔥 Top Commands",
                        value=cmd_text,
                        inline=False
                    )
                
                # Top users
                if user_stats:
                    user_text = "\n".join([f"**{user[0]}:** {user[1]} interactions" for user in user_stats[:5]])
                    embed.add_field(
                        name="👥 Most Active Users",
                        value=user_text,
                        inline=False
                    )
                
                embed.set_footer(text=f"Data from {time_ago.strftime('%Y-%m-%d %H:%M')} to now")
                
            finally:
                session.close()
                
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in interaction_logs command: {e}")
            await interaction.response.send_message("❌ An error occurred while fetching logs.", ephemeral=True)

    @app_commands.command(name="user_activity", description="View activity for a specific user")
    @app_commands.describe(user="User to check activity for", hours="Number of hours to look back (default: 24)")
    async def user_activity(self, interaction: discord.Interaction, user: discord.Member, hours: int = 24):
        try:
            if not self.is_admin(interaction.user):
                await interaction.response.send_message("❌ You don't have permission to use admin commands.", ephemeral=True)
                return

            session = get_db_session()
            
            # Calculate time range
            time_ago = datetime.utcnow() - timedelta(hours=hours)
            
            try:
                # Get user's interactions
                user_interactions = session.query(InteractionLog).filter(
                    InteractionLog.user_id == str(user.id),
                    InteractionLog.timestamp >= time_ago
                ).order_by(desc(InteractionLog.timestamp)).limit(20).all()
                
                # Get user's command usage
                user_commands = session.query(
                    InteractionLog.command_name,
                    func.count(InteractionLog.id).label('count')
                ).filter(
                    InteractionLog.user_id == str(user.id),
                    InteractionLog.timestamp >= time_ago,
                    InteractionLog.command_name.isnot(None)
                ).group_by(InteractionLog.command_name).order_by(desc('count')).all()
                
                total_count = len(user_interactions)
                
                embed = discord.Embed(
                    title=f"👤 Activity for {user.display_name}",
                    description=f"Activity for the last {hours} hours",
                    color=discord.Color.green()
                )
                
                embed.set_thumbnail(url=user.display_avatar.url)
                
                embed.add_field(
                    name="📊 Total Interactions",
                    value=f"**{total_count}** interactions",
                    inline=True
                )
                
                if user_commands:
                    cmd_text = "\n".join([f"**/{cmd[0]}:** {cmd[1]} times" for cmd in user_commands[:10]])
                    embed.add_field(
                        name="🔧 Commands Used",
                        value=cmd_text if len(cmd_text) <= 1024 else cmd_text[:1020] + "...",
                        inline=False
                    )
                
                if user_interactions:
                    recent_text = []
                    for log in user_interactions[:5]:
                        timestamp = log.timestamp.strftime("%H:%M:%S")
                        if log.command_name:
                            recent_text.append(f"**{timestamp}** - /{log.command_name}")
                        else:
                            recent_text.append(f"**{timestamp}** - {log.interaction_type}")
                    
                    embed.add_field(
                        name="🕒 Recent Activity",
                        value="\n".join(recent_text),
                        inline=False
                    )
                
                embed.set_footer(text=f"User ID: {user.id}")
                
            finally:
                session.close()
                
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error in user_activity command: {e}")
            await interaction.response.send_message("❌ An error occurred while fetching user activity.", ephemeral=True)

    # Command check to prevent disabled commands from running
    async def cog_check(self, ctx):
        """Global check for all commands in this cog"""
        return True  # Admin commands should always work

async def setup(bot):
    await bot.add_cog(AdminControl(bot)) 
import discord
from discord import app_commands
from discord.ext import commands
import logging
from models.database import get_db_session, get_user_by_discord_id

logger = logging.getLogger(__name__)

class HelpSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
        # Define command permissions and descriptions
        self.command_permissions = {
            # Commands available to ALL users
            'help': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '⚙️ System'},
            'points': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Gamification'},
            'leaderboard': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Gamification'},
            'rewards': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Gamification'},
            'redeem': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Gamification'},
            'set_birthday': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Celebrations'},
            'upcoming_celebrations': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🎉 Celebrations'},
            'checkin': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '⏰ Attendance'},
            'checkout': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '⏰ Attendance'},
            'my_tasks': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📋 Task Management'},
            'update_task': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📋 Task Management'},
            'request_leave': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📅 Leave Management'},
            'leave_balance': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📅 Leave Management'},
            'my_leaves': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📅 Leave Management'},
            'list_projects': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📊 Project Tracking'},
            'salary_details': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '💰 Payroll'},
            'report': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '📊 Reports'},
            'report_bug': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🐛 Bug Reporting'},
            'my_bugs': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🐛 Bug Reporting'},
            'bug_status': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🐛 Bug Reporting'},
            
            # Social/Treats commands available to ALL
            'give_chocolate': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_coffee': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_hug': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_flower': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_cake': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'high_five': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_star': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'give_pizza': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'compliment': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'motivate': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'random_joke': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'cheer_up': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            'social_stats': {'roles': ['admin', 'hr', 'management', 'employee'], 'category': '🍫 Social Treats'},
            
            # Manager+ commands
            'create_task': {'roles': ['admin', 'hr', 'management'], 'category': '📋 Task Management'},
            'create_project': {'roles': ['admin', 'hr', 'management'], 'category': '📊 Project Tracking'},
            'update_project': {'roles': ['admin', 'hr', 'management'], 'category': '📊 Project Tracking'},
            
            # HR+ commands
            'pending_leaves': {'roles': ['admin', 'hr'], 'category': '📅 Leave Management'},
            'approve_leave': {'roles': ['admin', 'hr'], 'category': '📅 Leave Management'},
            'reject_leave': {'roles': ['admin', 'hr'], 'category': '📅 Leave Management'},
            'create_employee': {'roles': ['admin', 'hr'], 'category': '👥 Employee Management'},
            'update_employee': {'roles': ['admin', 'hr'], 'category': '👥 Employee Management'},
            'delete_employee': {'roles': ['admin', 'hr'], 'category': '👥 Employee Management'},
            'employee_profile': {'roles': ['admin', 'hr'], 'category': '👥 Employee Management'},
            'update_salary': {'roles': ['admin', 'hr'], 'category': '💰 Payroll'},
            
            # Admin-only commands
            'admin_panel': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'cog_status': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'cog_disable': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'cog_enable': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'command_status': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'command_disable': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'command_enable': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'add_admin': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'remove_admin': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'reload_cog': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'interaction_logs': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'user_activity': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'add_points': {'roles': ['admin'], 'category': '🎉 Gamification'},
            'create_reward': {'roles': ['admin'], 'category': '🎉 Gamification'},
            'delete_reward': {'roles': ['admin'], 'category': '🎉 Gamification'},
            'role_commands': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
            'reload_settings': {'roles': ['admin'], 'category': '⚙️ Admin Controls'},
        }

    def determine_user_role(self, user_id: str, session) -> str:
        """Determine user's role from database or Discord permissions"""
        try:
            # First try to get role from database
            user = get_user_by_discord_id(session, user_id)
            if user and user.role:
                return user.role
            
            # If not in database, check Discord permissions
            # This would require the bot to have access to the guild
            # For now, default to employee
            return 'employee'
            
        except Exception as e:
            logger.error(f"Error determining user role: {e}")
            return 'employee'

    @app_commands.command(name="help", description="Show commands available to you based on your role")
    async def help(self, interaction: discord.Interaction):
        try:
            # Get user's role from database
            session = get_db_session()
            user_role = 'employee'  # Default role
            
            try:
                user_role = self.determine_user_role(str(interaction.user.id), session)
                logger.info(f"User {interaction.user.name} ({interaction.user.id}) has role: {user_role}")
            except Exception as e:
                logger.error(f"Error getting user role: {e}")
                user_role = 'employee'  # Fallback to employee
            finally:
                session.close()
            
            # Create help embed with role-specific title
            role_display = {
                'admin': '👑 Administrator',
                'hr': '👥 HR Manager', 
                'management': '📊 Manager',
                'employee': '👤 Employee'
            }
            
            help_embed = discord.Embed(
                title=f"🤖 Modexys Bot Help - {role_display.get(user_role, '👤 Employee')}",
                description=f"Here are the commands available to you as a **{user_role.title()}**:",
                color=discord.Color.blue()
            )
            
            # Filter commands based on user role
            allowed_commands = {}
            
            for cmd_name, cmd_info in self.command_permissions.items():
                if user_role in cmd_info['roles']:
                    category = cmd_info['category']
                    if category not in allowed_commands:
                        allowed_commands[category] = []
                    
                    # Get the actual command from bot to get description
                    bot_cmd = None
                    for cmd in self.bot.tree.get_commands():
                        if cmd.name == cmd_name:
                            bot_cmd = cmd
                            break
                    
                    if bot_cmd:
                        description = bot_cmd.description
                        # Truncate long descriptions
                        if len(description) > 60:
                            description = description[:60] + "..."
                        
                        cmd_text = f"**/{cmd_name}** - {description}"
                        allowed_commands[category].append(cmd_text)
            
            # Sort categories for consistent display
            category_order = [
                '⚙️ System',
                '📋 Task Management', 
                '📊 Project Tracking',
                '📅 Leave Management',
                '⏰ Attendance',
                '👥 Employee Management',
                '💰 Payroll',
                '📊 Reports',
                '🐛 Bug Reporting',
                '🎉 Gamification',
                '🎉 Celebrations',
                '🍫 Social Treats',
                '⚙️ Admin Controls',
            ]
            
            if not allowed_commands:
                help_embed.add_field(
                    name="📋 Available Commands", 
                    value="No commands available for your role.",
                    inline=False
                )
            else:
                # Add fields for each category in order
                for category in category_order:
                    if category in allowed_commands:
                        category_commands = allowed_commands[category]
                        
                        # Split long categories into multiple fields if needed
                        if len("\n".join(category_commands)) > 1000:
                            # Split into chunks
                            chunk_size = 0
                            current_chunk = []
                            chunk_num = 1
                            
                            for cmd in category_commands:
                                if chunk_size + len(cmd) + 1 > 1000:  # +1 for newline
                                    # Add current chunk
                                    help_embed.add_field(
                                        name=f"{category} ({chunk_num})",
                                        value="\n".join(current_chunk),
                                        inline=False
                                    )
                                    # Start new chunk
                                    current_chunk = [cmd]
                                    chunk_size = len(cmd)
                                    chunk_num += 1
                                else:
                                    current_chunk.append(cmd)
                                    chunk_size += len(cmd) + 1
                            
                            # Add final chunk
                            if current_chunk:
                                help_embed.add_field(
                                    name=f"{category} ({chunk_num})" if chunk_num > 1 else category,
                                    value="\n".join(current_chunk),
                                    inline=False
                                )
                        else:
                            help_embed.add_field(
                                name=category,
                                value="\n".join(category_commands),
                                inline=False
                            )
            
            # Add role-specific footer
            total_commands = sum(len(cmds) for cmds in allowed_commands.values())
            help_embed.set_footer(
                text=f"Showing {total_commands} commands for {user_role.title()} role • Use /command_name to run a command"
            )
            
            await interaction.response.send_message(embed=help_embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in help command: {e}")
            await interaction.response.send_message(
                "❌ Error showing help. Please try again.",
                ephemeral=True
            )
    
    def add_command_permission(self, command_name: str, roles: list, category: str):
        """Add or update a command's permission configuration"""
        self.command_permissions[command_name] = {
            'roles': roles,
            'category': category
        }
        logger.info(f"Added/updated permission for command '{command_name}': roles={roles}, category='{category}'")
    
    def get_user_allowed_commands(self, user_role: str) -> dict:
        """Get all commands allowed for a specific role, organized by category"""
        allowed_commands = {}
        
        for cmd_name, cmd_info in self.command_permissions.items():
            if user_role in cmd_info['roles']:
                category = cmd_info['category']
                if category not in allowed_commands:
                    allowed_commands[category] = []
                allowed_commands[category].append(cmd_name)
        
        return allowed_commands
    
    @app_commands.command(name="role_commands", description="Show what commands each role can access (Admin only)")
    async def role_commands(self, interaction: discord.Interaction):
        """Show command permissions by role - for admins to understand access levels"""
        try:
            # Check if user is admin
            session = get_db_session()
            try:
                user = get_user_by_discord_id(session, str(interaction.user.id))
                if not user or user.role != 'admin':
                    await interaction.response.send_message(
                        "❌ This command is only available to administrators.",
                        ephemeral=True
                    )
                    return
            finally:
                session.close()
            
            embed = discord.Embed(
                title="🔐 Command Permissions by Role",
                description="Overview of which roles can access which commands:",
                color=discord.Color.gold()
            )
            
            roles = ['employee', 'management', 'hr', 'admin']
            
            for role in roles:
                allowed_commands = self.get_user_allowed_commands(role)
                total_commands = sum(len(cmds) for cmds in allowed_commands.values())
                
                role_display = {
                    'admin': '👑 Administrator',
                    'hr': '👥 HR Manager', 
                    'management': '📊 Manager',
                    'employee': '👤 Employee'
                }
                
                categories = list(allowed_commands.keys())
                if len(categories) > 5:
                    category_text = f"{', '.join(categories[:5])}, +{len(categories)-5} more"
                else:
                    category_text = ', '.join(categories) if categories else "No commands"
                
                embed.add_field(
                    name=f"{role_display[role]} ({total_commands} commands)",
                    value=f"**Categories**: {category_text}",
                    inline=False
                )
            
            embed.set_footer(text="Use /help to see your specific commands")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in role_commands: {e}")
            await interaction.response.send_message(
                "❌ Error showing role commands. Please try again.",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(HelpSystem(bot)) 
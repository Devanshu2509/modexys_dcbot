import discord
from discord import app_commands
from discord.ext import commands
import logging

logger = logging.getLogger(__name__)

class HelpSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="help", description="Show all available commands")
    async def help(self, interaction: discord.Interaction):
        try:
            help_embed = discord.Embed(
                title="🤖 Modexys Bot Help",
                description="Here are all available commands organized by category:",
                color=discord.Color.blue()
            )
            
            commands = self.bot.tree.get_commands()
            if not commands:
                help_embed.add_field(
                    name="📋 Available Commands", 
                    value="No commands available",
                    inline=False
                )
            else:
                # Categorize commands based on their names/prefixes
                categories = {
                    "👥 Employee Management": [],
                    "📋 Task Management": [],
                    "📊 Project Tracking": [],
                    "⏰ Attendance & Leave": [],
                    "💰 Payroll": [],
                    "🎉 Celebrations & Gamification": [],
                    "⚙️ System": []
                }
                
                for cmd in commands:
                    cmd_text = f"**/{cmd.name}** - {cmd.description[:60]}{'...' if len(cmd.description) > 60 else ''}"
                    
                    # Categorize based on command name
                    if any(keyword in cmd.name.lower() for keyword in ['employee', 'staff', 'user', 'member']):
                        categories["👥 Employee Management"].append(cmd_text)
                    elif any(keyword in cmd.name.lower() for keyword in ['task', 'todo', 'assign']):
                        categories["📋 Task Management"].append(cmd_text)
                    elif any(keyword in cmd.name.lower() for keyword in ['project', 'sprint', 'milestone']):
                        categories["📊 Project Tracking"].append(cmd_text)
                    elif any(keyword in cmd.name.lower() for keyword in ['attendance', 'leave', 'time', 'clock']):
                        categories["⏰ Attendance & Leave"].append(cmd_text)
                    elif any(keyword in cmd.name.lower() for keyword in ['payroll', 'salary', 'pay']):
                        categories["💰 Payroll"].append(cmd_text)
                    elif any(keyword in cmd.name.lower() for keyword in ['celebrate', 'birthday', 'anniversary', 'achievement', 'gamification', 'points', 'leaderboard']):
                        categories["🎉 Celebrations & Gamification"].append(cmd_text)
                    else:
                        categories["⚙️ System"].append(cmd_text)
                
                # Add fields for each category that has commands
                for category_name, category_commands in categories.items():
                    if category_commands:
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
                                        name=f"{category_name} ({chunk_num})",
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
                                    name=f"{category_name} ({chunk_num})" if chunk_num > 1 else category_name,
                                    value="\n".join(current_chunk),
                                    inline=False
                                )
                        else:
                            help_embed.add_field(
                                name=category_name,
                                value="\n".join(category_commands),
                                inline=False
                            )
            
            help_embed.set_footer(text="Use /command_name to run a command • Descriptions truncated for display")
            await interaction.response.send_message(embed=help_embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error in help command: {e}")
            await interaction.response.send_message(
                "❌ Error showing help. Please try again.",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(HelpSystem(bot)) 
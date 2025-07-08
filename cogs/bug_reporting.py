"""
Bug Reporting Discord Cog
Handles bug reporting functionality via Discord commands and notifications
"""

import discord
from discord.ext import commands
from discord import app_commands
import logging
from datetime import datetime, timedelta
from typing import Optional

from models.database import (
    get_db_session, create_bug_report, get_bug_by_id, update_bug_status,
    assign_bug, create_bug_comment, BugReport, get_bug_statistics,
    get_user_by_discord_id, User
)

logger = logging.getLogger(__name__)

class BugReportingCog(commands.Cog):
    """Bug Reporting and Management Cog"""
    
    def __init__(self, bot):
        self.bot = bot
        # Configure your Discord channel IDs here
        self.BUG_REPORTS_CHANNEL_ID = None  # Set this to your bug reports channel ID
        self.DEVELOPER_CHANNEL_ID = None    # Set this to your developer channel ID
        
    @app_commands.command(name="report_bug", description="Report a new bug")
    async def report_bug(
        self, 
        interaction: discord.Interaction,
        title: str,
        description: str,
        severity: str = "medium"
    ):
        """Report a new bug via Discord"""
        
        session = get_db_session()
        try:
            # Create bug report
            bug = create_bug_report(
                session=session,
                title=title,
                description=description,
                reported_by=str(interaction.user.id),
                severity=severity
            )
            
            if bug:
                embed = discord.Embed(
                    title="✅ Bug Report Created",
                    description=f"Bug #{bug.id} has been created!",
                    color=discord.Color.green()
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(
                    "❌ Failed to create bug report.",
                    ephemeral=True
                )
                
        except Exception as e:
            logger.error(f"Error creating bug report: {str(e)}")
            await interaction.response.send_message(
                "❌ An error occurred.",
                ephemeral=True
            )
        finally:
            session.close()

async def setup(bot):
    """Setup function for the cog"""
    await bot.add_cog(BugReportingCog(bot))

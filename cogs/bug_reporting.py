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
    @app_commands.describe(
        title="Brief title describing the bug",
        description="Detailed description of the bug and steps to reproduce",
        severity="How critical this bug is"
    )
    @app_commands.choices(severity=[
        app_commands.Choice(name="🔴 Critical - System broken", value="critical"),
        app_commands.Choice(name="🟠 High - Major functionality affected", value="high"),
        app_commands.Choice(name="🟡 Medium - Minor issue", value="medium"),
        app_commands.Choice(name="🟢 Low - Cosmetic or minor", value="low")
    ])
    async def report_bug(
        self, 
        interaction: discord.Interaction,
        title: str,
        description: str,
        severity: str = "medium"
    ):
        """Report a new bug via Discord"""
        
        # Validate input
        if len(title) < 5:
            await interaction.response.send_message(
                "❌ Bug title must be at least 5 characters long.",
                ephemeral=True
            )
            return
            
        if len(description) < 20:
            await interaction.response.send_message(
                "❌ Bug description must be at least 20 characters long.",
                ephemeral=True
            )
            return
        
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
                # Create success embed
                embed = discord.Embed(
                    title="✅ Bug Report Created Successfully!",
                    description=f"**Bug #{bug.id}** has been logged and will be reviewed by the development team.",
                    color=discord.Color.green()
                )
                
                embed.add_field(
                    name="🐛 Bug Details",
                    value=f"**Title:** {title}\n**Severity:** {severity.title()}\n**Reported by:** {interaction.user.mention}",
                    inline=False
                )
                
                embed.add_field(
                    name="📝 Description",
                    value=f"```\n{description[:500]}{'...' if len(description) > 500 else ''}```",
                    inline=False
                )
                
                embed.add_field(
                    name="⏰ Next Steps",
                    value="• Bug will be reviewed by developers\n• You'll be notified of status updates\n• Bug will be tracked until resolution",
                    inline=False
                )
                
                embed.set_footer(text=f"Bug ID: #{bug.id} • Reported at {datetime.now().strftime('%Y-%m-%d %H:%M')}")
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                
                # Try to notify developers if channel is configured
                if self.BUG_REPORTS_CHANNEL_ID:
                    try:
                        channel = self.bot.get_channel(self.BUG_REPORTS_CHANNEL_ID)
                        if channel:
                            dev_embed = discord.Embed(
                                title="🐛 New Bug Report",
                                description=f"**{title}**\n\n{description[:1000]}{'...' if len(description) > 1000 else ''}",
                                color=discord.Color.red() if severity == "critical" else discord.Color.orange()
                            )
                            dev_embed.add_field(name="Severity", value=severity.title(), inline=True)
                            dev_embed.add_field(name="Reported by", value=interaction.user.mention, inline=True)
                            dev_embed.add_field(name="Bug ID", value=f"#{bug.id}", inline=True)
                            await channel.send(embed=dev_embed)
                    except Exception as e:
                        logger.error(f"Failed to notify developers: {e}")
                
            else:
                await interaction.response.send_message(
                    "❌ Failed to create bug report. Please try again.",
                    ephemeral=True
                )
                
        except Exception as e:
            logger.error(f"Error creating bug report: {str(e)}")
            error_embed = discord.Embed(
                title="❌ Error Creating Bug Report",
                description="Something went wrong while creating the bug report. Please try again later.",
                color=discord.Color.red()
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)
        finally:
            session.close()

    @app_commands.command(name="my_bugs", description="View bugs you've reported")
    async def my_bugs(self, interaction: discord.Interaction):
        """View bugs reported by the current user"""
        try:
            session = get_db_session()
            user_id = str(interaction.user.id)
            
            # Get bugs reported by this user
            bugs = session.query(BugReport).filter_by(reported_by=user_id).order_by(BugReport.created_at.desc()).limit(10).all()
            
            if not bugs:
                embed = discord.Embed(
                    title="🐛 Your Bug Reports",
                    description="You haven't reported any bugs yet.",
                    color=discord.Color.blue()
                )
                embed.add_field(
                    name="💡 Need to report a bug?",
                    value="Use `/report_bug` to submit a new bug report!",
                    inline=False
                )
            else:
                embed = discord.Embed(
                    title=f"🐛 Your Bug Reports ({len(bugs)})",
                    description="Here are the bugs you've reported:",
                    color=discord.Color.blue()
                )
                
                for bug in bugs[:5]:  # Show first 5 bugs
                    status_emoji = {
                        'open': '🔴',
                        'in_progress': '🟡',
                        'resolved': '🟢',
                        'closed': '⚫'
                    }.get(bug.status, '❓')
                    
                    severity_emoji = {
                        'critical': '🔴',
                        'high': '🟠',
                        'medium': '🟡',
                        'low': '🟢'
                    }.get(bug.severity, '⚪')
                    
                    embed.add_field(
                        name=f"{status_emoji} Bug #{bug.id} - {bug.title[:50]}{'...' if len(bug.title) > 50 else ''}",
                        value=f"**Status:** {bug.status.replace('_', ' ').title()}\n**Severity:** {severity_emoji} {bug.severity.title()}\n**Created:** {bug.created_at.strftime('%Y-%m-%d')}\n**Description:** {bug.description[:100]}{'...' if len(bug.description) > 100 else ''}",
                        inline=False
                    )
                
                if len(bugs) > 5:
                    embed.set_footer(text=f"Showing 5 of {len(bugs)} bugs. Use the web interface for full details.")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching user bugs: {e}")
            await interaction.response.send_message(
                "❌ Error fetching your bug reports. Please try again.",
                ephemeral=True
            )
        finally:
            session.close()

    @app_commands.command(name="bug_status", description="Check the status of a specific bug")
    @app_commands.describe(bug_id="ID of the bug to check")
    async def bug_status(self, interaction: discord.Interaction, bug_id: int):
        """Check the status of a specific bug"""
        try:
            session = get_db_session()
            
            # Get the bug
            bug = session.query(BugReport).filter_by(id=bug_id).first()
            
            if not bug:
                await interaction.response.send_message(
                    f"❌ Bug #{bug_id} not found.",
                    ephemeral=True
                )
                return
            
            # Check if user can view this bug (either reporter or admin/hr)
            user_id = str(interaction.user.id)
            user = get_user_by_discord_id(session, user_id)
            can_view = (bug.reported_by == user_id or 
                       (user and user.role in ['admin', 'hr']))
            
            if not can_view:
                await interaction.response.send_message(
                    "❌ You don't have permission to view this bug.",
                    ephemeral=True
                )
                return
            
            # Create status embed
            status_emoji = {
                'open': '🔴',
                'in_progress': '🟡',
                'resolved': '🟢',
                'closed': '⚫'
            }.get(bug.status, '❓')
            
            severity_emoji = {
                'critical': '🔴',
                'high': '🟠',
                'medium': '🟡',
                'low': '🟢'
            }.get(bug.severity, '⚪')
            
            embed = discord.Embed(
                title=f"🐛 Bug #{bug.id} Status",
                description=f"**{bug.title}**",
                color=discord.Color.blue()
            )
            
            embed.add_field(
                name="📊 Status",
                value=f"{status_emoji} {bug.status.replace('_', ' ').title()}",
                inline=True
            )
            
            embed.add_field(
                name="⚠️ Severity",
                value=f"{severity_emoji} {bug.severity.title()}",
                inline=True
            )
            
            embed.add_field(
                name="👤 Reporter",
                value=f"<@{bug.reported_by}>",
                inline=True
            )
            
            embed.add_field(
                name="📅 Created",
                value=bug.created_at.strftime('%Y-%m-%d %H:%M'),
                inline=True
            )
            
            if bug.updated_at and bug.updated_at != bug.created_at:
                embed.add_field(
                    name="🔄 Last Updated",
                    value=bug.updated_at.strftime('%Y-%m-%d %H:%M'),
                    inline=True
                )
            
            embed.add_field(
                name="📝 Description",
                value=f"```\n{bug.description}```",
                inline=False
            )
            
            if bug.assigned_to:
                embed.add_field(
                    name="👷 Assigned To",
                    value=f"<@{bug.assigned_to}>",
                    inline=True
                )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error checking bug status: {e}")
            await interaction.response.send_message(
                "❌ Error checking bug status. Please try again.",
                ephemeral=True
            )
        finally:
            session.close()

async def setup(bot):
    """Setup function for the cog"""
    await bot.add_cog(BugReportingCog(bot))

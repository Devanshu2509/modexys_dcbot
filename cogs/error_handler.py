import discord
from discord.ext import commands
import traceback
import sys
from datetime import datetime
from models.database import get_db_session, InteractionLog
import inspect
import platform

class ErrorHandler(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.error_channel_id = None  # You can set this to a specific channel ID for logging

    def create_error_embed(self, error, ctx=None):
        """Create a detailed error embed with system information"""
        # Create the main error embed
        embed = discord.Embed(
            title="❌ Error Report",
            color=discord.Color.red(),
            timestamp=datetime.utcnow()
        )

        # Add error type and message
        embed.add_field(
            name="Error Type",
            value=f"```py\n{type(error).__name__}```",
            inline=False
        )
        
        embed.add_field(
            name="Error Message",
            value=f"```py\n{str(error)}```",
            inline=False
        )

        # Add traceback information
        tb = ''.join(traceback.format_exception(type(error), error, error.__traceback__))
        # Trim traceback if it's too long
        if len(tb) > 1000:
            tb = tb[:997] + "..."
        
        embed.add_field(
            name="Traceback",
            value=f"```py\n{tb}```",
            inline=False
        )

        # Add context information if available
        if ctx:
            context_info = (
                f"**Command:** {ctx.command}\n"
                f"**Channel:** {ctx.channel.name} ({ctx.channel.id})\n"
                f"**User:** {ctx.author} ({ctx.author.id})\n"
                f"**Message:** {ctx.message.content}\n"
                f"**Time:** {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}"
            )
            embed.add_field(
                name="Context Information",
                value=context_info,
                inline=False
            )

        # Add system information
        sys_info = (
            f"**Python Version:** {platform.python_version()}\n"
            f"**Discord.py Version:** {discord.__version__}\n"
            f"**OS:** {platform.system()} {platform.release()}\n"
            f"**Bot Latency:** {round(self.bot.latency * 1000)}ms"
        )
        embed.add_field(
            name="System Information",
            value=sys_info,
            inline=False
        )

        return embed

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        """Handle command errors and provide detailed feedback"""
        # Get the original error if it's wrapped in CommandInvokeError
        error = getattr(error, 'original', error)
        
        # Create error embed
        error_embed = self.create_error_embed(error, ctx)
        
        # Send error message to the channel where the error occurred
        try:
            await ctx.send(embed=error_embed)
        except discord.HTTPException:
            # If the embed is too large, send a simplified version
            simple_embed = discord.Embed(
                title="❌ Error Occurred",
                description=f"```py\n{type(error).__name__}: {str(error)}```",
                color=discord.Color.red()
            )
            await ctx.send(embed=simple_embed)

        # Log the error to database
        session = get_db_session()
        try:
            log_entry = InteractionLog(
                user_id=str(ctx.author.id),
                user_name=str(ctx.author),
                interaction_type="error",
                command_name=ctx.command.name if ctx.command else None,
                content=str(error),
                channel_id=str(ctx.channel.id),
                channel_name=str(ctx.channel),
                guild_id=str(ctx.guild.id) if ctx.guild else None,
                guild_name=str(ctx.guild) if ctx.guild else None,
                status="error",
                error_message=str(traceback.format_exc())
            )
            session.add(log_entry)
            session.commit()
        finally:
            session.close()

    @commands.command(name="error_history")
    @commands.has_permissions(administrator=True)
    async def error_history(self, ctx, limit: int = 5):
        """Show recent error history"""
        session = get_db_session()
        try:
            errors = session.query(InteractionLog).filter_by(
                interaction_type="error"
            ).order_by(
                InteractionLog.timestamp.desc()
            ).limit(limit).all()

            if not errors:
                await ctx.send("No errors found in the history.")
                return

            for error in errors:
                embed = discord.Embed(
                    title=f"Error Report - {error.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}",
                    color=discord.Color.orange(),
                    timestamp=error.timestamp
                )
                
                embed.add_field(
                    name="Command",
                    value=error.command_name or "N/A",
                    inline=True
                )
                
                embed.add_field(
                    name="User",
                    value=f"{error.user_name} ({error.user_id})",
                    inline=True
                )
                
                embed.add_field(
                    name="Channel",
                    value=f"{error.channel_name} ({error.channel_id})",
                    inline=True
                )
                
                embed.add_field(
                    name="Error Message",
                    value=f"```py\n{error.content[:1000]}```",
                    inline=False
                )
                
                await ctx.send(embed=embed)
        finally:
            session.close()

    @commands.command(name="clear_errors")
    @commands.has_permissions(administrator=True)
    async def clear_errors(self, ctx, days: int = 30):
        """Clear error logs older than specified days"""
        session = get_db_session()
        try:
            from datetime import timedelta
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            
            deleted = session.query(InteractionLog).filter(
                InteractionLog.interaction_type == "error",
                InteractionLog.timestamp < cutoff_date
            ).delete()
            
            session.commit()
            
            embed = discord.Embed(
                title="🗑️ Error Logs Cleared",
                description=f"Deleted {deleted} error logs older than {days} days",
                color=discord.Color.green()
            )
            await ctx.send(embed=embed)
        finally:
            session.close()

async def setup(bot):
    await bot.add_cog(ErrorHandler(bot)) 
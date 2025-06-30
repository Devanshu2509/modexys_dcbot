import discord
from discord import app_commands
from discord.ext import commands
from models.database import User, get_db_session
import logging
import os
from datetime import datetime

from utils.timezone import get_ist_now, format_ist_time, format_ist_date

logger = logging.getLogger(__name__)

# Visual constants for payroll system
PAYROLL_VISUALS = {
    'salary_gif': 'https://media.giphy.com/media/67ThRZlYBvibtdF9JH/giphy.gif',  # Money/salary GIF
    'payslip_gif': 'https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif',  # Document/payslip GIF
    'update_gif': 'https://media.giphy.com/media/35HTaxVJWzp2QOShct/giphy.gif',  # Success/update GIF
    'security_image': 'https://images.unsplash.com/photo-1563013544-824ae1b704d3?w=800&h=400&fit=crop',
    'success_color': 0x27AE60,
    'info_color': 0x3498DB,
    'warning_color': 0xF39C12,
    'error_color': 0xE74C3C,
    'gold_color': 0xFFD700,
}

def get_hr_role_id():
    """Safely get HR role ID from environment variable"""
    try:
        hr_role_id = os.getenv('HR_ROLE_ID')
        if hr_role_id and hr_role_id.isdigit():
            return int(hr_role_id)
        return None
    except (ValueError, TypeError):
        return None

def is_hr_user(user) -> bool:
    """Check if user has HR role"""
    hr_role_id = get_hr_role_id()
    if not hr_role_id:
        return False
    return any(role.id == hr_role_id for role in user.roles)

def check_hr_permissions(ctx):
    """Check if user has HR permissions"""
    return is_hr_user(ctx.author)

class PayrollSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _check_hr_permission(self, ctx) -> bool:
        """Check if user has HR role"""
        hr_role_id = get_hr_role_id()
        return hr_role_id and any(role.id == hr_role_id for role in ctx.author.roles)

    @app_commands.command(name="salary_details", description="View your salary details (DM only for security)")
    async def salary_details(self, interaction: discord.Interaction):
        try:
            # This command should only work in DMs for security
            if not isinstance(interaction.channel, discord.DMChannel):
                error_embed = discord.Embed(
                    title="🔒 Security Required",
                    description="**For your privacy and security, please use this command in a DM with me!** 🛡️",
                    color=PAYROLL_VISUALS['warning_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/3oEjHCWdU7F4hkcudy/giphy.gif")
                error_embed.add_field(
                    name="💡 How to DM", 
                    value="1. Click on my profile\n2. Send me a direct message\n3. Use `/salary_details` there!", 
                    inline=False
                )
                error_embed.set_footer(text="Your salary information is confidential! 🔐")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(interaction.user.id)).first()
            
            if not employee:
                error_embed = discord.Embed(
                    title="❌ No Employee Record",
                    description="**No salary information found!** 📋\n*Please contact HR to set up your employee profile.*",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.set_footer(text="Contact your HR department for assistance! 📞")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Create beautiful salary details embed
            embed = discord.Embed(
                title="💰 Your Salary Information",
                description="**Confidential Salary Details** 🔒\n*This information is private and secure.*",
                color=PAYROLL_VISUALS['gold_color']
            )
            
            embed.set_author(name=f"📊 {interaction.user.name}'s Payroll", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Salary information with beautiful styling
            if employee.salary is not None:
                embed.add_field(
                    name="💵 Base Salary", 
                    value=f"```yaml\n${employee.salary:,.2f}```", 
                    inline=True
                )
            else:
                embed.add_field(
                    name="💵 Base Salary", 
                    value=f"```yaml\nNot set```", 
                    inline=True
                )
            embed.add_field(
                name="🏢 Department", 
                value=f"```yaml\n{employee.department or 'Not specified'}```", 
                inline=True
            )
            embed.add_field(
                name="👤 Employee Name", 
                value=f"```yaml\n{employee.real_name or employee.name or 'Not specified'}```", 
                inline=True
            )
            
            if employee.join_date:
                embed.add_field(
                    name="📅 Join Date", 
                    value=f"```yaml\n{employee.join_date.strftime('%B %d, %Y')}```", 
                    inline=True
                )
            
            # Add security banner
            embed.set_image(url=PAYROLL_VISUALS['salary_gif'])
            embed.set_footer(text="🔒 This information is confidential and secure • Access detailed payslip via web portal")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching salary details: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Load Salary Details",
                description="Something went wrong while fetching your salary information! 🔄",
                color=PAYROLL_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="update_salary", description="Update an employee's salary (HR only)")
    @app_commands.describe(
        user="Employee whose salary to update",
        new_salary="New salary amount (must be positive)"
    )
    @app_commands.default_permissions(administrator=True)
    async def update_salary(self, interaction: discord.Interaction, user: discord.Member, new_salary: float):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to update salary information!",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if new_salary <= 0:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Salary Amount",
                    description="**Salary must be a positive number!** 💸\n*Please enter a valid salary amount.*",
                    color=PAYROLL_VISUALS['warning_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(user.id)).first()
            
            if not employee:
                error_embed = discord.Embed(
                    title="❌ Employee Not Found",
                    description=f"**No employee record found for {user.name}!** 📋\n*Please create an employee profile first.*",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.add_field(name="💡 Tip", value="Contact HR to set up the employee profile!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            old_salary = employee.salary
            employee.salary = new_salary
            session.commit()
            
            # Create beautiful salary update confirmation
            embed = discord.Embed(
                title="✅ Salary Updated Successfully!",
                description=f"**{user.name}'s salary has been updated!** 💰",
                color=PAYROLL_VISUALS['success_color']
            )
            
            embed.set_author(name=f"💼 HR Action by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)
            
            # Salary update details
            embed.add_field(
                name="👤 Employee", 
                value=f"```yaml\n{user.name}```", 
                inline=True
            )
            embed.add_field(
                name="💵 Old Salary", 
                value=f"```yaml\n${old_salary:,.2f}```" if old_salary is not None else f"```yaml\nNot set```", 
                inline=True
            )
            embed.add_field(
                name="💰 New Salary", 
                value=f"```yaml\n${new_salary:,.2f}```", 
                inline=True
            )
            
            # Calculate percentage change
            if old_salary and old_salary > 0:
                percentage_change = ((new_salary - old_salary) / old_salary) * 100
                change_emoji = "📈" if percentage_change > 0 else "📉"
                embed.add_field(
                    name=f"{change_emoji} Change", 
                    value=f"```yaml\n{percentage_change:+.1f}%```", 
                    inline=True
                )
            
            embed.set_image(url=PAYROLL_VISUALS['update_gif'])
            embed.set_footer(text=f"Updated by {interaction.user.name} • Employee will be notified via DM")
            
            await interaction.response.send_message(embed=embed)
            
            # Notify employee with beautiful DM
            try:
                dm_embed = discord.Embed(
                    title="💰 Salary Update Notification",
                    description=f"**Great news!** Your salary has been updated! ✨",
                    color=PAYROLL_VISUALS['success_color']
                )
                dm_embed.add_field(name="💵 New Salary", value=f"${new_salary:,.2f}", inline=True)
                dm_embed.add_field(name="📅 Effective Date", value=datetime.now().strftime('%B %d, %Y'), inline=True)
                dm_embed.set_image(url=PAYROLL_VISUALS['salary_gif'])
                dm_embed.set_footer(text="Congratulations! 🎉")
                
                await user.send(embed=dm_embed)
            except Exception as e:
                logger.error(f"Failed to notify employee about salary update: {e}")
            
        except Exception as e:
            logger.error(f"Error updating salary: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Update Salary",
                description="Something went wrong while updating the salary! 🔄",
                color=PAYROLL_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)



async def setup(bot):
    await bot.add_cog(PayrollSystem(bot))
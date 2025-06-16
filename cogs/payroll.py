import discord
from discord import app_commands
from discord.ext import commands
from models.database import User, get_db_session
import logging
import os
from datetime import datetime
import pandas as pd
import io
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
            embed.set_footer(text="🔒 This information is confidential and secure • Use /payslip to get detailed payslip")
            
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

    @app_commands.command(name="payslip", description="Get your salary slip (DM only for security)")
    @app_commands.describe(month="Month in MM-YYYY format (e.g., 04-2024)")
    async def payslip(self, interaction: discord.Interaction, month: str):
        try:
            # This command should only work in DMs for security
            if not isinstance(interaction.channel, discord.DMChannel):
                error_embed = discord.Embed(
                    title="🔒 Security Required",
                    description="**For your privacy, please use this command in a DM with me!** 🛡️",
                    color=PAYROLL_VISUALS['warning_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/3oEjHCWdU7F4hkcudy/giphy.gif")
                error_embed.add_field(
                    name="💡 How to DM", 
                    value="1. Click on my profile\n2. Send me a direct message\n3. Use `/payslip MM-YYYY` there!", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            try:
                payslip_date = datetime.strptime(month, "%m-%Y")
                month_num = payslip_date.month
                year_num = payslip_date.year
            except ValueError:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Format",
                    description="**Please use MM-YYYY format!** 📅\n*Example: 04-2024 for April 2024*",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.add_field(
                    name="✅ Correct Format", 
                    value="```\n04-2024 (April 2024)\n12-2023 (December 2023)```", 
                    inline=False
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            from models.database import SalarySlip, EmployeeSalaryDetails
            
            # Check if user exists
            employee = session.query(User).filter_by(discord_id=str(interaction.user.id)).first()
            if not employee:
                error_embed = discord.Embed(
                    title="❌ No Employee Record",
                    description="**No employee record found!** 📋\n*Please contact HR to set up your profile.*",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.set_footer(text="Contact HR for assistance! 📞")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Look for salary slip for the requested month/year
            salary_slip = session.query(SalarySlip).filter_by(
                user_id=str(interaction.user.id),
                pay_period_month=month_num,
                pay_period_year=year_num
            ).first()
            
            if not salary_slip:
                error_embed = discord.Embed(
                    title="📄 No Salary Slip Found",
                    description=f"**No salary slip found for {payslip_date.strftime('%B %Y')}!** 📅\n*HR hasn't generated your salary slip for this period yet.*",
                    color=PAYROLL_VISUALS['warning_color']
                )
                error_embed.add_field(
                    name="💡 What to do?", 
                    value="• Contact HR to generate your salary slip\n• Check if the month/year is correct\n• Try a different month", 
                    inline=False
                )
                error_embed.set_footer(text="Contact HR if you believe this is an error! 📞")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Get employee details for bank info
            employee_details = session.query(EmployeeSalaryDetails).filter_by(id=salary_slip.employee_salary_details_id).first()
            
            # Create beautiful salary slip embed
            embed = discord.Embed(
                title=f"📄 Official Salary Slip - {payslip_date.strftime('%B %Y')}",
                description="**Confidential Salary Document** 🏢\n*Generated by HR Department*",
                color=PAYROLL_VISUALS['info_color']
            )
            
            embed.set_author(name=f"💼 {interaction.user.name}'s Salary Slip", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Employee information
            embed.add_field(
                name="👤 Employee Name", 
                value=f"```yaml\n{employee.name or interaction.user.name}```", 
                inline=True
            )
            embed.add_field(
                name="🏢 Department", 
                value=f"```yaml\n{employee_details.department if employee_details else employee.department or 'Not specified'}```", 
                inline=True
            )
            embed.add_field(
                name="📅 Pay Period", 
                value=f"```yaml\n{payslip_date.strftime('%B %Y')}```", 
                inline=True
            )
            
            # Attendance details
            embed.add_field(
                name="📊 Paid Days", 
                value=f"```yaml\n{salary_slip.paid_days} days```", 
                inline=True
            )
            embed.add_field(
                name="📉 LOP Days", 
                value=f"```yaml\n{salary_slip.lop_days} days```", 
                inline=True
            )
            embed.add_field(
                name="📋 Status", 
                value=f"```yaml\n{salary_slip.status.title() if salary_slip.status else 'Generated'}```", 
                inline=True
            )
            
            # Salary breakdown
            earnings_breakdown = salary_slip.get_earnings_breakdown()
            deductions_breakdown = salary_slip.get_deductions_breakdown()
            
            # Show top 3 earnings
            earnings_text = ""
            for i, (component, amount) in enumerate(list(earnings_breakdown.items())[:3]):
                if amount > 0:
                    earnings_text += f"• {component}: Rs. {amount:,.2f}\n"
            if len(earnings_breakdown) > 3:
                earnings_text += f"• ... and {len(earnings_breakdown) - 3} more"
            
            embed.add_field(
                name="💰 Earnings (Top 3)", 
                value=f"```yaml\n{earnings_text or 'No earnings data'}```", 
                inline=True
            )
            
            # Show top 3 deductions
            deductions_text = ""
            for i, (component, amount) in enumerate(list(deductions_breakdown.items())[:3]):
                if amount > 0:
                    deductions_text += f"• {component}: Rs. {amount:,.2f}\n"
            if len(deductions_breakdown) > 3:
                deductions_text += f"• ... and {len(deductions_breakdown) - 3} more"
            
            embed.add_field(
                name="📉 Deductions (Top 3)", 
                value=f"```yaml\n{deductions_text or 'No deductions'}```", 
                inline=True
            )
            
            # Totals
            embed.add_field(
                name="💵 Gross Earnings", 
                value=f"```yaml\nRs. {salary_slip.gross_earnings:,.2f}```", 
                inline=True
            )
            embed.add_field(
                name="📊 Total Deductions", 
                value=f"```yaml\nRs. {salary_slip.total_deductions:,.2f}```", 
                inline=True
            )
            embed.add_field(
                name="💰 Net Salary", 
                value=f"```diff\n+ Rs. {salary_slip.net_salary:,.2f}```", 
                inline=True
            )
            
            # Bank details if available
            if employee_details and employee_details.bank_name:
                embed.add_field(
                    name="🏦 Bank Details", 
                    value=f"```yaml\nBank: {employee_details.bank_name}\nAccount: ***{employee_details.bank_account_number[-4:] if employee_details.bank_account_number else 'N/A'}```", 
                    inline=False
                )
            
            # Add web app link for detailed view
            embed.add_field(
                name="🌐 View Full Details", 
                value=f"[Click here to view complete salary slip](http://localhost:5000/salary-slip/view/{salary_slip.id})", 
                inline=False
            )
            
            embed.set_image(url=PAYROLL_VISUALS['payslip_gif'])
            embed.set_footer(text=f"🔒 Generated on {salary_slip.created_at.strftime('%d/%m/%Y')} • Confidential Document")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching salary slip: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Fetch Salary Slip",
                description="Something went wrong while fetching your salary slip! 🔄",
                color=PAYROLL_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="bulk_salary_update", description="Get template for bulk salary update (HR only)")
    @app_commands.default_permissions(administrator=True)
    async def bulk_salary_update(self, interaction: discord.Interaction):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to perform bulk salary updates!",
                    color=PAYROLL_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Create beautiful template information embed
            embed = discord.Embed(
                title="📊 Bulk Salary Update Template",
                description="**Excel template for bulk salary updates** 📋\n*Download, fill, and upload back for processing.*",
                color=PAYROLL_VISUALS['info_color']
            )
            
            embed.set_author(name=f"🛠️ Generated by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            
            embed.add_field(
                name="📝 Instructions", 
                value="```\n1. Download the template file\n2. Fill in Discord ID, Current Salary, New Salary\n3. Save the file\n4. Contact HR for upload processing```", 
                inline=False
            )
            
            embed.add_field(
                name="⚠️ Important Notes", 
                value="• Use exact Discord IDs\n• Verify current salaries\n• Double-check new amounts\n• Save as Excel format", 
                inline=False
            )
            
            # Create template with sample data
            sample_data = pd.DataFrame({
                'Discord ID': ['123456789012345678', '987654321098765432'],
                'Current Salary': [50000.00, 60000.00],
                'New Salary': [55000.00, 65000.00],
                'Notes': ['Promotion increase', 'Annual raise']
            })
            
            # Save template to buffer
            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                # Create empty template
                empty_df = pd.DataFrame(columns=['Discord ID', 'Current Salary', 'New Salary', 'Notes'])
                empty_df.to_excel(writer, index=False, sheet_name='Salary_Updates')
                
                # Add sample data sheet
                sample_data.to_excel(writer, index=False, sheet_name='Sample_Data')
            buffer.seek(0)
            
            # Create file
            file = discord.File(buffer, filename=f"salary_update_template_{datetime.now().strftime('%Y%m%d')}.xlsx")
            
            embed.set_image(url="https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif")  # Spreadsheet/work GIF
            embed.set_footer(text="📋 Template generated • Fill and return to HR for processing")
            
            await interaction.response.send_message(embed=embed, file=file, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error creating salary update template: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Template",
                description="Something went wrong while creating the template! 🔄",
                color=PAYROLL_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(PayrollSystem(bot))
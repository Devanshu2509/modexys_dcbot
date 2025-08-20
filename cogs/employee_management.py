import discord
from discord import app_commands
from discord.ext import commands
from models.database import User, get_db_session
from datetime import datetime
import logging
import os

logger = logging.getLogger(__name__)

# Visual constants for employee management
EMPLOYEE_VISUALS = {
    'create_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdDNscmNuaHk2M2l2bmk0cmdrNnU2M3BzcjhsOXJ6aTQ2ejkwbTRqZiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Ae7SI3LoPYj8Q/giphy.gif',  # Welcome/new employee GIF
    'update_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdm5tYTgwZjRvazJmaXBqMW41OWJxdml4OHEwejc0NXYwbzk0NXJhMSZlcD12MV9naWZzX3NlYXJjaCZjdD1n/Q81NcsY6YxK7jxnr4v/giphy.gif',  # Update/success GIF
    'delete_gif': 'https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExbzI2ZmwyaGpsZnNwZ3FudDltZmg4bGhlMWpzdDN0ejlmaDRoNmxnYiZlcD12MV9naWZzX3NlYXJjaCZjdD1n/gaRQFqBj7JrvBk6wkk/giphy.gif',  # Delete/removal GIF
    'profile_image': 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800&h=400&fit=crop',
    'success_color': 0x27AE60,  # Green
    'info_color': 0x3498DB,     # Blue
    'warning_color': 0xF39C12,  # Orange
    'error_color': 0xE74C3C,    # Red
    'create_color': 0x2ECC71,   # Light Green
    'update_color': 0x3498DB,   # Blue
    'delete_color': 0xE74C3C,   # Red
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

class EmployeeManagement(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="create_employee", description="Create a new employee profile (HR only)")
    @app_commands.describe(
        user="Discord user to create employee profile for",
        name="Full name of the employee",
        email="Employee's email address",
        role="Job role/position",
        department="Department they belong to",
        join_date="Join date in YYYY-MM-DD format",
        salary="Annual salary (optional)"
    )
    @app_commands.default_permissions(administrator=True)
    async def create_employee(
        self, 
        interaction: discord.Interaction, 
        user: discord.Member, 
        name: str, 
        email: str, 
        role: str, 
        department: str, 
        join_date: str,
        salary: float = None
    ):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to create employee profiles!",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Validate email format (basic check)
            if '@' not in email or '.' not in email.split('@')[1]:
                error_embed = discord.Embed(
                    title="❌ Invalid Email Format",
                    description="**Please provide a valid email address!** 📧\n*Example: john.doe@company.com*",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Parse join date
            try:
                join_dt = datetime.strptime(join_date, "%Y-%m-%d")
            except ValueError:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Format",
                    description="**Please use YYYY-MM-DD format for join date!** 📅\n*Example: 2024-01-15*",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.add_field(
                    name="✅ Correct Format", 
                    value="```\n2024-01-15 (January 15, 2024)\n2023-12-01 (December 1, 2023)```", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Validate salary if provided
            if salary is not None and salary < 0:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Salary",
                    description="**Salary must be a positive number!** 💰",
                    color=EMPLOYEE_VISUALS['warning_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            session = get_db_session()
            
            # Check if employee already exists
            existing_employee = session.query(User).filter_by(discord_id=str(user.id)).first()
            if existing_employee:
                error_embed = discord.Embed(
                    title="❌ Employee Already Exists",
                    description=f"**{user.name} already has an employee profile!** 👤\n*Use `/update_employee` to modify their details.*",
                    color=EMPLOYEE_VISUALS['warning_color']
                )
                error_embed.add_field(
                    name="Existing Profile", 
                    value=f"**Name:** {existing_employee.real_name or existing_employee.name}\n**Role:** {existing_employee.role}\n**Department:** {existing_employee.department}", 
                    inline=False
                )
                error_embed.set_footer(text="Use /update_employee to modify existing profiles")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Create new employee
            new_employee = User(
                discord_id=str(user.id),
                discord_username=f"{user.name}#{user.discriminator}",
                name=user.display_name or user.name,
                real_name=name,
                email=email,
                password_hash='DISCORD_OAUTH_USER',  # Required for database constraint
                role=role,
                department=department,
                join_date=join_dt,
                salary=salary,
                is_active=True
            )

            session.add(new_employee)
            session.commit()

            # Create beautiful confirmation embed
            embed = discord.Embed(
                title="👥 Employee Profile Created Successfully!",
                description=f"**Welcome to the team, {name}!** 🎉\n*Employee profile has been created and linked to {user.mention}*",
                color=EMPLOYEE_VISUALS['create_color']
            )

            embed.set_author(name=f"🆕 Created by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)

            # Employee details
            embed.add_field(
                name="👤 Employee Details", 
                value=f"**Name:** {name}\n**Email:** {email}\n**Discord:** {user.mention}", 
                inline=True
            )
            embed.add_field(
                name="💼 Job Information", 
                value=f"**Role:** {role}\n**Department:** {department}\n**Join Date:** {join_dt.strftime('%B %d, %Y')}", 
                inline=True
            )
            
            if salary:
                embed.add_field(
                    name="💰 Compensation", 
                    value=f"```yaml\n${salary:,.2f} annually```", 
                    inline=True
                )

            embed.add_field(
                name="🔗 System Integration", 
                value="• Attendance tracking enabled\n• Leave requests available\n• Gamification system active\n• Payroll system linked", 
                inline=False
            )

            embed.set_image(url=EMPLOYEE_VISUALS['create_gif'])
            embed.set_footer(text=f"Employee ID: {new_employee.id} • Created on {datetime.now().strftime('%B %d, %Y')}")

            await interaction.response.send_message(embed=embed)

            # Send welcome DM to the new employee
            try:
                welcome_dm = discord.Embed(
                    title="🎉 Welcome to the Team!",
                    description=f"**Hi {name}!** Your employee profile has been created! 🌟",
                    color=EMPLOYEE_VISUALS['create_color']
                )
                welcome_dm.add_field(
                    name="🚀 You can now use:", 
                    value="• `/checkin` & `/checkout` for attendance\n• `/request_leave` for leave requests\n• `/points` to check your gamification status\n• `/salary_details` for payroll info (DM only)", 
                    inline=False
                )
                welcome_dm.set_footer(text="Welcome aboard! 🚀")
                
                await user.send(embed=welcome_dm)
            except:
                pass  # User has DMs disabled

            # Log the creation
            logger.info(f"Employee profile created for {user.name} ({user.id}) by {interaction.user.name}")

        except Exception as e:
            logger.error(f"Error creating employee: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Employee",
                description="Something went wrong while creating the employee profile! 🔄",
                color=EMPLOYEE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="update_employee", description="Update an employee's profile information (HR only)")
    @app_commands.describe(
        user="Employee to update",
        field="Field to update (name, email, role, department, salary)",
        value="New value for the field"
    )
    @app_commands.choices(field=[
        app_commands.Choice(name="Name", value="name"),
        app_commands.Choice(name="Email", value="email"),
        app_commands.Choice(name="Role", value="role"),
        app_commands.Choice(name="Department", value="department"),
        app_commands.Choice(name="Salary", value="salary"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def update_employee(
        self, 
        interaction: discord.Interaction, 
        user: discord.Member, 
        field: str, 
        value: str
    ):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to update employee profiles!",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(user.id)).first()

            if not employee:
                error_embed = discord.Embed(
                    title="❌ Employee Not Found",
                    description=f"**No employee profile found for {user.name}!** 👤\n*Create one first using `/create_employee`*",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.add_field(name="💡 Tip", value="Use `/create_employee` to create a new profile!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Store old value for comparison
            old_value = getattr(employee, field)

            # Validate and update the field
            if field == "name":
                employee.real_name = value
                employee.name = value  # Also update display name
            elif field == "email":
                if '@' not in value or '.' not in value.split('@')[1]:
                    error_embed = discord.Embed(
                        title="❌ Invalid Email Format",
                        description="**Please provide a valid email address!** 📧",
                        color=EMPLOYEE_VISUALS['error_color']
                    )
                    await interaction.response.send_message(embed=error_embed, ephemeral=True)
                    return
                employee.email = value

            elif field == "salary":
                try:
                    salary_value = float(value)
                    if salary_value < 0:
                        raise ValueError("Negative salary")
                    employee.salary = salary_value
                    value = f"${salary_value:,.2f}"  # Format for display
                except ValueError:
                    error_embed = discord.Embed(
                        title="❌ Invalid Salary",
                        description="**Salary must be a positive number!** 💰",
                        color=EMPLOYEE_VISUALS['error_color']
                    )
                    await interaction.response.send_message(embed=error_embed, ephemeral=True)
                    return

            else:  # name, role, department
                setattr(employee, field, value)

            employee.updated_at = datetime.now()
            session.commit()

            # Create beautiful update confirmation
            embed = discord.Embed(
                title="✅ Employee Profile Updated!",
                description=f"**{user.name}'s profile has been successfully updated!** 🔄",
                color=EMPLOYEE_VISUALS['update_color']
            )

            embed.set_author(name=f"🛠️ Updated by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)

            # Show the change
            embed.add_field(
                name="📝 Field Updated", 
                value=f"```yaml\n{field.title()}```", 
                inline=True
            )
            embed.add_field(
                name="📊 Old Value", 
                value=f"```yaml\n{old_value or 'Not set'}```", 
                inline=True
            )
            embed.add_field(
                name="🆕 New Value", 
                value=f"```yaml\n{value}```", 
                inline=True
            )

            # Show current complete profile
            embed.add_field(
                name="👤 Current Profile", 
                value=f"**Name:** {employee.name}\n**Email:** {employee.email}\n**Role:** {employee.role}\n**Department:** {employee.department}", 
                inline=False
            )

            if employee.salary:
                embed.add_field(
                    name="💰 Salary", 
                    value=f"${employee.salary:,.2f} annually", 
                    inline=True
                )

            embed.set_image(url=EMPLOYEE_VISUALS['update_gif'])
            embed.set_footer(text=f"Last updated: {datetime.now().strftime('%B %d, %Y at %I:%M %p')}")

            await interaction.response.send_message(embed=embed)

            # Notify employee of important changes
            if field in ['role', 'department', 'salary']:
                try:
                    notify_embed = discord.Embed(
                        title="📢 Profile Update Notification",
                        description=f"Your employee profile has been updated! 📝",
                        color=EMPLOYEE_VISUALS['info_color']
                    )
                    notify_embed.add_field(
                        name=f"Updated Field: {field.title()}", 
                        value=f"New value: **{value}**", 
                        inline=False
                    )
                    notify_embed.set_footer(text="If you have questions, please contact HR.")
                    
                    await user.send(embed=notify_embed)
                except:
                    pass  # User has DMs disabled

            # Log the update
            logger.info(f"Employee {user.name} ({user.id}) updated by {interaction.user.name}: {field} = {value}")

        except Exception as e:
            logger.error(f"Error updating employee: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Update Employee",
                description="Something went wrong while updating the employee profile! 🔄",
                color=EMPLOYEE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="delete_employee", description="Delete an employee profile (HR only)")
    @app_commands.describe(user="Employee to delete from the system")
    @app_commands.default_permissions(administrator=True)
    async def delete_employee(self, interaction: discord.Interaction, user: discord.Member):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to delete employee profiles!",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(user.id)).first()

            if not employee:
                error_embed = discord.Embed(
                    title="❌ Employee Not Found",
                    description=f"**No employee profile found for {user.name}!** 👤\n*There's nothing to delete.*",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Store employee info before deletion
            employee_info = {
                'name': employee.real_name or employee.name,
                'email': employee.email,
                'role': employee.role,
                'department': employee.department,
                'join_date': employee.join_date,
                'salary': employee.salary,
                'employee_id': employee.id
            }

            # Soft delete the employee
            employee.is_active = False
            session.commit()

            # Create beautiful deletion confirmation
            embed = discord.Embed(
                title="🗑️ Employee Profile Deleted",
                description=f"**{employee_info['name']}'s profile has been permanently removed!** ⚠️",
                color=EMPLOYEE_VISUALS['delete_color']
            )

            embed.set_author(name=f"🛠️ Deleted by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)

            # Show deleted employee info
            embed.add_field(
                name="👤 Deleted Employee", 
                value=f"**Name:** {employee_info['name']}\n**Email:** {employee_info['email']}\n**Discord:** {user.mention}", 
                inline=True
            )
            embed.add_field(
                name="💼 Job Information", 
                value=f"**Role:** {employee_info['role']}\n**Department:** {employee_info['department']}\n**Join Date:** {employee_info['join_date'].strftime('%B %d, %Y') if employee_info['join_date'] else 'Not set'}", 
                inline=True
            )
            
            if employee_info['salary']:
                embed.add_field(
                    name="💰 Salary", 
                    value=f"${employee_info['salary']:,.2f}", 
                    inline=True
                )

            embed.add_field(
                name="⚠️ Important Notes", 
                value="• This action cannot be undone\n• All employee data has been removed\n• User can no longer access HR features\n• Historical records may be preserved", 
                inline=False
            )

            embed.set_image(url=EMPLOYEE_VISUALS['delete_gif'])
            embed.set_footer(text=f"Employee ID: {employee_info['employee_id']} • Deleted on {datetime.now().strftime('%B %d, %Y')}")

            await interaction.response.send_message(embed=embed)

            # Notify the user about profile deletion
            try:
                farewell_embed = discord.Embed(
                    title="👋 Employee Profile Removed",
                    description=f"Your employee profile has been removed from the system.",
                    color=EMPLOYEE_VISUALS['warning_color']
                )
                farewell_embed.add_field(
                    name="📢 What this means:", 
                    value="• You no longer have access to HR features\n• Attendance tracking is disabled\n• Leave requests are unavailable\n• Payroll access is removed", 
                    inline=False
                )
                farewell_embed.set_footer(text="Contact HR if you believe this was done in error.")
                
                await user.send(embed=farewell_embed)
            except:
                pass  # User has DMs disabled

            # Log the deletion
            logger.info(f"Employee profile deleted for {user.name} ({user.id}) by {interaction.user.name}")

        except Exception as e:
            logger.error(f"Error deleting employee: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Delete Employee",
                description="Something went wrong while deleting the employee profile! 🔄",
                color=EMPLOYEE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="employee_profile", description="View an employee's complete profile (HR only)")
    @app_commands.describe(user="Employee to view profile for")
    @app_commands.default_permissions(administrator=True)
    async def employee_profile(self, interaction: discord.Interaction, user: discord.Member):
        try:
            # Check HR permission
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to view employee profiles!",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            session = get_db_session()
            employee = session.query(User).filter_by(discord_id=str(user.id)).first()

            if not employee:
                error_embed = discord.Embed(
                    title="❌ Employee Not Found",
                    description=f"**No employee profile found for {user.name}!** 👤\n*Create one using `/create_employee`*",
                    color=EMPLOYEE_VISUALS['error_color']
                )
                error_embed.add_field(name="💡 Tip", value="Use `/create_employee` to create a new profile!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Create beautiful profile view
            embed = discord.Embed(
                title="👤 Employee Profile",
                description=f"**Complete profile for {employee.real_name or employee.name}** 📋",
                color=EMPLOYEE_VISUALS['info_color']
            )

            embed.set_author(name=f"👁️ Viewed by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=user.display_avatar.url)

            # Basic Information
            embed.add_field(
                name="👤 Personal Information", 
                value=f"**Name:** {employee.real_name or employee.name}\n**Email:** {employee.email}\n**Discord:** {user.mention}\n**Employee ID:** #{employee.id}", 
                inline=True
            )

            # Job Information
            embed.add_field(
                name="💼 Job Information", 
                value=f"**Role:** {employee.role}\n**Department:** {employee.department}\n**Join Date:** {employee.join_date.strftime('%B %d, %Y') if employee.join_date else 'Not set'}", 
                inline=True
            )

            # Compensation
            if employee.salary:
                embed.add_field(
                    name="💰 Compensation", 
                    value=f"```yaml\n${employee.salary:,.2f} annually```", 
                    inline=True
                )

            # Personal Details
            if employee.birth_date:
                embed.add_field(
                    name="🎂 Birthday", 
                    value=employee.birth_date.strftime('%B %d'), 
                    inline=True
                )

            # System Information
            embed.add_field(
                name="🔧 System Information", 
                value=f"**Created:** {employee.created_at.strftime('%B %d, %Y')}\n**Last Updated:** {employee.updated_at.strftime('%B %d, %Y')}", 
                inline=False
            )

            embed.set_image(url=EMPLOYEE_VISUALS['profile_image'])
            embed.set_footer(text="Use /update_employee to modify details • /delete_employee to remove")

            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error viewing employee profile: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Load Profile",
                description="Something went wrong while loading the employee profile! 🔄",
                color=EMPLOYEE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(EmployeeManagement(bot)) 
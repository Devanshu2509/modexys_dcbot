import discord
from discord import app_commands
from discord.ext import commands
from models.database import Attendance, get_db_session
from datetime import datetime, timedelta
import pandas as pd
import io
import logging
import os
from typing import Optional, List
from utils.timezone import get_ist_now, convert_to_ist, format_ist_time, format_ist_date
import random

logger = logging.getLogger(__name__)

# Status emojis and colors
ATTENDANCE_STATUS = {
    'present': {'emoji': '✅', 'color': discord.Color.green(), 'name': 'Present'},
    'late': {'emoji': '⚠️', 'color': discord.Color.orange(), 'name': 'Late'},
    'absent': {'emoji': '❌', 'color': discord.Color.red(), 'name': 'Absent'},
    'half_day': {'emoji': '➗', 'color': discord.Color.yellow(), 'name': 'Half Day'}
}

# Work schedule configuration (IST times)
WORK_HOURS = {
    'start': 10,  # 9 AM IST
    'end': 18,   # 5 PM IST
    'late_threshold': 30,  # 15 minutes
    'half_day_hours': 5    # Minimum hours for half day
}

# Visual constants for better UI
VISUAL_ASSETS = {
    'checkin_gif': 'https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif',  # Work/office GIF
    'checkout_gif': 'https://media.giphy.com/media/3o7abKhOpu0NwenH3O/giphy.gif',  # Success/celebration GIF
    'report_image': 'https://media.giphy.com/media/xT9IgG50Fb7Mi0prBC/giphy.gif',  # Analytics GIF
    'error_image': 'https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif',  # Error/confused GIF
    'brand_color': 0x4A90E2,  # Beautiful blue
    'success_color': 0x50C878,  # Emerald green
    'warning_color': 0xFFB347,  # Peach orange
    'error_color': 0xFF6B6B,  # Coral red
    'info_color': 0x9B59B6,  # Purple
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

def format_duration(hours: float) -> str:
    """Format hours into a readable duration"""
    total_minutes = int(hours * 60)
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours}h {minutes}m"

def get_attendance_status(check_in: datetime, total_hours: float = None) -> dict:
    """Determine attendance status based on check-in time and total hours"""
    ist_check_in = convert_to_ist(check_in)
    work_start = ist_check_in.replace(hour=WORK_HOURS['start'], minute=0, second=0, microsecond=0)
    late_threshold = work_start + timedelta(minutes=WORK_HOURS['late_threshold'])
    
    if ist_check_in > late_threshold:
        status = 'late'
    elif total_hours and total_hours < WORK_HOURS['half_day_hours']:
        status = 'half_day'
    else:
        status = 'present'
    
    return ATTENDANCE_STATUS[status]

def create_attendance_embed(record: Attendance, user=None, include_summary=False) -> discord.Embed:
    """Create a beautiful attendance embed with visual enhancements"""
    if record.check_out:
        status = get_attendance_status(record.check_in, record.total_hours)
    else:
        status = get_attendance_status(record.check_in)
    
    embed = discord.Embed(
        color=VISUAL_ASSETS['success_color'] if status['name'] == 'Present' else VISUAL_ASSETS['warning_color'],
        timestamp=get_ist_now()
    )
    
    if user:
        embed.set_author(
            name=f"✨ {user.name}'s Attendance", 
            icon_url=user.display_avatar.url
        )
        embed.set_thumbnail(url=user.display_avatar.url)
    
    # Add a beautiful banner image
    embed.set_image(url="https://images.unsplash.com/photo-1497032628192-86f99bcd76bc?w=800&h=200&fit=crop")
    
    # Add check-in information with better styling
    check_in_time = format_ist_time(record.check_in)
    embed.add_field(
        name="🕒 Check-in Time",
        value=f"```yaml\n{check_in_time}```\n{status['emoji']} **{status['name']}**",
        inline=True
    )
    
    # Add check-out information if available
    if record.check_out:
        check_out_time = format_ist_time(record.check_out)
        duration = format_duration(record.total_hours)
        embed.add_field(
            name="🏁 Check-out Time",
            value=f"```yaml\n{check_out_time}```\n⏱️ **{duration}**",
            inline=True
        )
    
    # Add visual separator
    embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━━━━━", value="", inline=False)
    
    # Add summary if requested
    if include_summary and record.total_hours:
        expected_hours = WORK_HOURS['end'] - WORK_HOURS['start']
        completion = (record.total_hours / expected_hours) * 100
        
        # Create a progress bar
        progress_bar = "█" * int(completion / 10) + "░" * (10 - int(completion / 10))
        
        embed.add_field(
            name="📊 Daily Summary",
            value=f"```\nExpected: {expected_hours}h\nCompleted: {format_duration(record.total_hours)}\nProgress: {progress_bar} {completion:.1f}%```",
            inline=False
        )
    
    # Add footer with cute message
    cute_messages = [
        "Keep up the great work! 🌟",
        "You're doing amazing! 💪",
        "Another productive day! 🚀",
        "Excellence in action! ✨"
    ]
    embed.set_footer(
        text=random.choice(cute_messages),
        icon_url="https://cdn.discordapp.com/emojis/852558825401344060.png"  # Cute star emoji
    )
    
    return embed

class AttendanceSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        super().__init__()
        
    @app_commands.command(name="checkin", description="Record your check-in time")
    async def checkin(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            current_time = get_ist_now()
            today = current_time.date()
            
            # Check if already checked in today
            existing_record = session.query(Attendance).filter(
                Attendance.user_id == str(interaction.user.id),
                Attendance.date == today
            ).first()
            
            if existing_record and existing_record.check_in:
                error_embed = discord.Embed(
                    title="⏰ Already Checked In",
                    description=f"You already checked in at **{format_ist_time(existing_record.check_in)}**",
                    color=VISUAL_ASSETS['warning_color']
                )
                error_embed.set_thumbnail(url=VISUAL_ASSETS['error_image'])
                error_embed.set_footer(text="Have a productive day! 😊")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if not existing_record:
                attendance = Attendance(
                    user_id=str(interaction.user.id),
                    date=today,
                    check_in=current_time
                )
                session.add(attendance)
            else:
                existing_record.check_in = current_time
            
            session.commit()
            
            # Send notifications to admin/HR about check-in
            try:
                from models.database import User, create_web_notification, get_user_display_name
                from utils.discord_messaging import send_discord_notification
                
                admin_users = session.query(User).filter(
                    User.role.in_(['admin', 'hr']),
                    User.is_active == True
                ).all()
                
                user_name = get_user_display_name(session, str(interaction.user.id))
                
                for admin in admin_users:
                    if admin.discord_id:
                        # Create web notification
                        create_web_notification(
                            session=session,
                            user_id=admin.discord_id,
                            title=f"Employee Check-in: {user_name}",
                            message=f"{user_name} checked in at {format_ist_time(current_time)} via Discord",
                            notification_type='attendance',
                            priority='low',
                            icon='🟢',
                            color='green',
                            action_url='/attendance/daily',
                            action_text='View Attendance'
                        )
                        
                        # Send Discord notification
                        send_discord_notification(
                            user_id=admin.discord_id,
                            message_type='attendance_checkin',
                            title='Employee Check-in (Discord)',
                            description=f"📍 **{user_name}** checked in at **{format_ist_time(current_time)}** via Discord bot",
                            embed_data={
                                'color': 0x28a745,
                                'fields': [
                                    {'name': 'Employee', 'value': user_name, 'inline': True},
                                    {'name': 'Time', 'value': format_ist_time(current_time), 'inline': True},
                                    {'name': 'Source', 'value': 'Discord Bot', 'inline': True}
                                ]
                            },
                            priority='low'
                        )
                
                session.commit()
            except Exception as e:
                logger.error(f"Error sending check-in notifications: {e}")
            
            # Create beautiful check-in embed
            embed = create_attendance_embed(attendance if not existing_record else existing_record, user=interaction.user)
            embed.title = "🎯 Check-in Recorded Successfully!"
            embed.color = VISUAL_ASSETS['success_color']
            
            # Add GIF for visual appeal
            embed.set_image(url=VISUAL_ASSETS['checkin_gif'])
            
            # Add work schedule information with better styling
            work_end = current_time.replace(hour=WORK_HOURS['end'], minute=0, second=0, microsecond=0)
            if work_end < current_time:
                work_end = work_end + timedelta(days=1)
            remaining_time = format_duration((work_end - current_time).total_seconds() / 3600)
            
            embed.add_field(
                name="📅 Today's Schedule",
                value=f"```diff\n+ Work ends at: {format_ist_time(work_end)}\n+ Remaining time: {remaining_time}```",
                inline=False
            )
            
            # Add motivational message
            motivational_messages = [
                "Time to shine! ✨",
                "Let's make today amazing! 🚀",
                "Ready to conquer the day! 💪",
                "Your journey to success starts now! 🌟"
            ]
            embed.description = f"**{random.choice(motivational_messages)}**"
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error recording check-in: {e}")
            error_embed = discord.Embed(
                title="❌ Oops! Something went wrong",
                description="Failed to record check-in. Please try again in a moment! 🔄",
                color=VISUAL_ASSETS['error_color']
            )
            error_embed.set_thumbnail(url=VISUAL_ASSETS['error_image'])
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="checkout", description="Record your check-out time")
    async def checkout(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            current_time = get_ist_now()
            today = current_time.date()
            
            # Get today's attendance record
            attendance = session.query(Attendance).filter(
                Attendance.user_id == str(interaction.user.id),
                Attendance.date == today
            ).first()
            
            if not attendance or not attendance.check_in:
                error_embed = discord.Embed(
                    title="⚠️ No Check-in Found",
                    description="You haven't checked in today! Please check in first. 📝",
                    color=VISUAL_ASSETS['warning_color']
                )
                error_embed.set_thumbnail(url=VISUAL_ASSETS['error_image'])
                error_embed.add_field(
                    name="💡 Quick Tip",
                    value="Use `/checkin` to start your workday!",
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if attendance.check_out:
                error_embed = discord.Embed(
                    title="👋 Already Checked Out",
                    description=f"You already checked out at **{format_ist_time(attendance.check_out)}**",
                    color=VISUAL_ASSETS['info_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/3oriO0OEd9QIDdllqo/giphy.gif")
                error_embed.set_footer(text="Hope you had a great day! 🌟")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            attendance.check_out = current_time
            check_in_time = attendance.check_in if attendance.check_in.tzinfo else get_ist_now().tzinfo.localize(attendance.check_in)
            duration = current_time - check_in_time
            attendance.total_hours = duration.total_seconds() / 3600
            
            session.commit()
            
            # Send notifications to admin/HR about check-out
            try:
                from models.database import User, create_web_notification, get_user_display_name
                from utils.discord_messaging import send_discord_notification
                
                admin_users = session.query(User).filter(
                    User.role.in_(['admin', 'hr']),
                    User.is_active == True
                ).all()
                
                user_name = get_user_display_name(session, str(interaction.user.id))
                
                for admin in admin_users:
                    if admin.discord_id:
                        # Create web notification
                        create_web_notification(
                            session=session,
                            user_id=admin.discord_id,
                            title=f"Employee Check-out: {user_name}",
                            message=f"{user_name} checked out at {format_ist_time(current_time)} via Discord (Total: {attendance.total_hours:.1f}h)",
                            notification_type='attendance',
                            priority='low',
                            icon='🔴',
                            color='orange',
                            action_url='/attendance/daily',
                            action_text='View Attendance'
                        )
                        
                        # Send Discord notification
                        send_discord_notification(
                            user_id=admin.discord_id,
                            message_type='attendance_checkout',
                            title='Employee Check-out (Discord)',
                            description=f"🏁 **{user_name}** checked out at **{format_ist_time(current_time)}** via Discord bot",
                            embed_data={
                                'color': 0xffc107,
                                'fields': [
                                    {'name': 'Employee', 'value': user_name, 'inline': True},
                                    {'name': 'Check-out Time', 'value': format_ist_time(current_time), 'inline': True},
                                    {'name': 'Total Hours', 'value': f'{attendance.total_hours:.1f}h', 'inline': True},
                                    {'name': 'Source', 'value': 'Discord Bot', 'inline': True}
                                ]
                            },
                            priority='low'
                        )
                
                session.commit()
            except Exception as e:
                logger.error(f"Error sending check-out notifications: {e}")
            
            # Create beautiful check-out embed
            embed = create_attendance_embed(attendance, user=interaction.user, include_summary=True)
            embed.title = "🎉 Check-out Recorded Successfully!"
            embed.color = VISUAL_ASSETS['success_color']
            
            # Add celebration GIF
            embed.set_image(url=VISUAL_ASSETS['checkout_gif'])
            
            # Add farewell message based on time with better styling
            if attendance.total_hours >= 8:
                embed.description = "**🌟 Outstanding work today! You've completed a full day!**\n*Time to relax and recharge! 🛋️*"
            elif attendance.total_hours >= 6:
                embed.description = "**✨ Great effort today! Well done!**\n*Enjoy your evening! 🌅*"
            else:
                embed.description = "**💫 Thank you for your work today!**\n*See you tomorrow! 👋*"
            
            # Add achievement badges
            if attendance.total_hours >= 10:
                embed.add_field(name="🏆 Achievement Unlocked", value="**Overtime Champion!** 💪", inline=False)
            elif attendance.total_hours >= 8:
                embed.add_field(name="⭐ Achievement Unlocked", value="**Full Day Warrior!** 🗡️", inline=False)
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error recording check-out: {e}")
            error_embed = discord.Embed(
                title="❌ Oops! Something went wrong",
                description="Failed to record check-out. Please try again in a moment! 🔄",
                color=VISUAL_ASSETS['error_color']
            )
            error_embed.set_thumbnail(url=VISUAL_ASSETS['error_image'])
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="report", description="Generate attendance report")
    @app_commands.describe(
        user="User to generate report for (optional)",
        period="Report period (daily/weekly/monthly)",
        report_format="Report format (summary/detailed)"
    )
    async def attendance_report(
        self,
        interaction: discord.Interaction,
        period: str,
        report_format: str,
        user: Optional[discord.Member] = None
    ):
        try:
            # Check permissions for viewing others' reports
            if user and user != interaction.user:
                if not is_hr_user(interaction.user):
                    error_embed = discord.Embed(
                        title="❌ Permission Denied",
                        description="You don't have permission to view others' attendance!",
                        color=VISUAL_ASSETS['error_color']
                    )
                    error_embed.set_thumbnail(url=VISUAL_ASSETS['error_image'])
                    await interaction.response.send_message(embed=error_embed, ephemeral=True)
                    return
                target_user = user
            else:
                target_user = interaction.user
            
            session = get_db_session()
            today = get_ist_now().date()
            
            # Calculate date range
            if period.lower() == "daily":
                start_date = today
                date_format = '%B %d, %Y'
                period_text = today.strftime(date_format)
            elif period.lower() == "weekly":
                start_date = today - timedelta(days=today.weekday())
                date_format = '%B %d'
                period_text = f"{start_date.strftime(date_format)} - {today.strftime(date_format)}, {today.year}"
            else:  # monthly
                start_date = today.replace(day=1)
                date_format = '%B %Y'
                period_text = start_date.strftime(date_format)
            
            # Query attendance records
            records = session.query(Attendance).filter(
                Attendance.user_id == str(target_user.id),
                Attendance.date >= start_date,
                Attendance.date <= today
            ).order_by(Attendance.date.desc()).all()
            
            if not records:
                embed = discord.Embed(
                    title="📊 Attendance Report",
                    description="No attendance records found for the selected period!",
                    color=discord.Color.blue()
                )
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Create main summary embed
            main_embed = discord.Embed(
                title=f"📊 Attendance Report - {period_text}",
                color=discord.Color.blue(),
                timestamp=get_ist_now()
            )
            main_embed.set_author(name=target_user.name, icon_url=target_user.display_avatar.url)
            
            # Calculate statistics
            total_days = (today - start_date).days + 1
            present_days = len([r for r in records if r.check_in and r.check_out])
            late_days = len([r for r in records if r.check_in and r.check_in.astimezone(get_ist_now().tzinfo).hour >= WORK_HOURS['start'] + 1])
            total_hours = sum(r.total_hours or 0 for r in records)
            avg_hours = total_hours / present_days if present_days > 0 else 0
            
            # Add summary statistics
            main_embed.add_field(
                name="📅 Attendance Overview",
                value=f"Working Days: {total_days}\n"
                      f"Present Days: {present_days}\n"
                      f"Absent Days: {total_days - present_days}\n"
                      f"Late Days: {late_days}",
                inline=True
            )
            
            main_embed.add_field(
                name="⏱️ Hours Summary",
                value=f"Total Hours: {format_duration(total_hours)}\n"
                      f"Average Hours: {format_duration(avg_hours)}\n"
                      f"Expected Hours: {format_duration(total_days * 8)}",
                inline=True
            )
            
            # Calculate attendance percentage
            attendance_percentage = (present_days / total_days) * 100
            main_embed.add_field(
                name="📈 Attendance Rate",
                value=f"{attendance_percentage:.1f}%",
                inline=True
            )
            
            await interaction.response.send_message(embed=main_embed)
            
            # Send detailed report if requested
            if report_format.lower() == "detailed":
                # Group records by week for better organization
                current_week = None
                week_embeds = []
                
                for record in records:
                    week_num = record.date.isocalendar()[1]
                    
                    if week_num != current_week:
                        if current_week is not None:
                            await interaction.response.send_message(embed=week_embed)
                        current_week = week_num
                        week_embed = discord.Embed(
                            title=f"Week {week_num}",
                            color=discord.Color.blue()
                        )
                    
                    if record.check_in and record.check_out:
                        status = get_attendance_status(record.check_in, record.total_hours)
                        value = (
                            f"{status['emoji']} {status['name']}\n"
                            f"🕒 In: {format_ist_time(record.check_in)}\n"
                            f"🏁 Out: {format_ist_time(record.check_out)}\n"
                            f"⏱️ Hours: {format_duration(record.total_hours)}"
                        )
                    else:
                        value = "❌ Incomplete Record"
                    
                    week_embed.add_field(
                        name=f"📅 {format_ist_date(record.date)}",
                        value=value,
                        inline=True
                    )
                
                if current_week is not None:
                    await interaction.response.send_message(embed=week_embed)
            
            # Generate Excel report for HR
            if user and is_hr_user(interaction.user):
                # Create a simple text-based detailed report instead of Excel
                report_text = f"📊 **Detailed Attendance Report for {target_user.name}**\n\n"
                for record in records:
                    if record.check_in and record.check_out:
                        status = get_attendance_status(record.check_in, record.total_hours)
                        report_text += (
                            f"📅 {format_ist_date(record.date)} ({record.date.strftime('%A')})\n"
                            f"  🕒 In: {format_ist_time(record.check_in)}\n"
                            f"  🏁 Out: {format_ist_time(record.check_out)}\n"
                            f"  ⏱️ Hours: {format_duration(record.total_hours)}\n"
                            f"  📋 Status: {status['emoji']} {status['name']}\n\n"
                        )
                    else:
                        report_text += f"📅 {format_ist_date(record.date)}: ❌ Incomplete Record\n\n"
                
                # Send as a text file if the report is too long
                if len(report_text) > 1900:
                    import io
                    buffer = io.StringIO(report_text)
                    file = discord.File(
                        io.BytesIO(report_text.encode()),
                        filename=f"attendance_report_{target_user.name}_{period}_{get_ist_now().strftime('%Y%m%d')}.txt"
                    )
                    await interaction.followup.send("📊 Detailed Text Report:", file=file)
                else:
                    detail_embed = discord.Embed(
                        title="📊 Detailed Report",
                        description=report_text,
                        color=discord.Color.blue()
                    )
                    await interaction.followup.send(embed=detail_embed)
            
        except Exception as e:
            logger.error(f"Error generating attendance report: {e}")
            error_embed = discord.Embed(
                title="❌ Error",
                description="Failed to generate attendance report. Please try again.",
                color=discord.Color.red()
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(AttendanceSystem(bot)) 
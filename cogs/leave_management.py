import discord
from discord import app_commands
from discord.ext import commands
from models.database import LeaveRequest, get_db_session, get_or_create_user_leave_balance, update_leave_balance_on_request, update_leave_balance_on_approval, update_leave_balance_on_rejection
from datetime import datetime
import logging
import os

logger = logging.getLogger(__name__)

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

# Visual constants for leave management
LEAVE_VISUALS = {
    'vacation_gif': 'https://media.giphy.com/media/l0HlN5Y28D9MzzcRy/giphy.gif',  # Vacation/beach GIF
    'calendar_gif': 'https://media.giphy.com/media/3o7abKhOpu0NwenH3O/giphy.gif',  # Calendar GIF
    'approved_gif': 'https://media.giphy.com/media/35HTaxVJWzp2QOShct/giphy.gif',  # Celebration GIF
    'pending_gif': 'https://media.giphy.com/media/tXL4FHPSnVJ0A/giphy.gif',  # Waiting/clock GIF
    'rejected_gif': 'https://media.giphy.com/media/3oEjHAUOqG3lSS0f1C/giphy.gif',  # Sad/rejection GIF
    'background_image': 'https://images.unsplash.com/photo-1506905925346-21bda4d32df4?w=800&h=300&fit=crop',
    'success_color': 0x27AE60,
    'pending_color': 0xF39C12,
    'info_color': 0x3498DB,
    'error_color': 0xE74C3C,
}

def create_leave_status_embed(start_date: str, end_date: str, reason: str, days: int, status: str = "pending") -> discord.Embed:
    """Create a beautiful leave request embed"""
    status_config = {
        'pending': {
            'emoji': '⏳',
            'title': '🏖️ Leave Request Submitted Successfully!',
            'color': LEAVE_VISUALS['pending_color'],
            'description': '**Your request is now pending approval!** ✨\n*We\'ll notify you once it\'s reviewed.*'
        },
        'approved': {
            'emoji': '✅', 
            'title': '🎉 Leave Request Approved!',
            'color': LEAVE_VISUALS['success_color'],
            'description': '**Congratulations! Your leave has been approved!** 🌟\n*Time to plan your time off!*'
        },
        'rejected': {
            'emoji': '❌',
            'title': '😔 Leave Request Not Approved',
            'color': LEAVE_VISUALS['error_color'],
            'description': '**Your request couldn\'t be approved this time.** 💔\n*Feel free to discuss with your manager.*'
        }
    }
    
    config = status_config.get(status, status_config['pending'])
    
    embed = discord.Embed(
        title=config['title'],
        description=config['description'],
        color=config['color']
    )
    
    # Add beautiful styling
    embed.add_field(
        name="📅 Start Date", 
        value=f"```yaml\n{start_date}```", 
        inline=True
    )
    embed.add_field(
        name="📅 End Date", 
        value=f"```yaml\n{end_date}```", 
        inline=True
    )
    embed.add_field(
        name="📊 Duration", 
        value=f"```yaml\n{days} day{'s' if days != 1 else ''}```", 
        inline=True
    )
    
    embed.add_field(
        name="📝 Reason", 
        value=f"```\n{reason}```", 
        inline=False
    )
    
    embed.add_field(
        name="🔍 Status", 
        value=f"```diff\n{config['emoji']} {status.upper()}```", 
        inline=False
    )
    
    # Add appropriate GIF
    if status == 'pending':
        embed.set_image(url=LEAVE_VISUALS['pending_gif'])
    elif status == 'approved':
        embed.set_image(url=LEAVE_VISUALS['approved_gif'])
    else:
        embed.set_image(url=LEAVE_VISUALS['vacation_gif'])
    
    # Add motivational footer
    footers = [
        "Work-life balance is important! 🌈",
        "Taking breaks makes you more productive! 💪", 
        "Rest and recharge! ⚡",
        "You deserve this time off! 🌟"
    ]
    import random
    embed.set_footer(text=random.choice(footers))
    
    return embed

class LeaveManagementSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="request_leave", description="Submit a leave request")
    @app_commands.describe(
        start_date="Start date (YYYY-MM-DD)",
        end_date="End date (YYYY-MM-DD)", 
        leave_type="Type of leave",
        reason="Reason for leave"
    )
    @app_commands.choices(leave_type=[
        app_commands.Choice(name="Earned Leave (EL/PL)", value="earned_leave"),
        app_commands.Choice(name="Casual Leave (CL)", value="casual_leave"),
        app_commands.Choice(name="Sick Leave (SL)", value="sick_leave"),
        app_commands.Choice(name="Compensatory Off", value="comp_off"),
        app_commands.Choice(name="Leave Without Pay (LWP)", value="lwp")
    ])
    async def request_leave(self, interaction: discord.Interaction, start_date: str, end_date: str, leave_type: str, reason: str):
        try:
            # Parse dates
            start_dt = datetime.strptime(start_date, "%Y-%m-%d")
            end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            
            if start_dt > end_dt:
                error_embed = discord.Embed(
                    title="⚠️ Invalid Date Range",
                    description="**Oops!** Start date must be before end date! 📅",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(name="💡 Tip", value="Double-check your dates and try again!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
                
            if start_dt < datetime.now().replace(hour=0, minute=0, second=0, microsecond=0):
                error_embed = discord.Embed(
                    title="⏰ Past Date Error",
                    description="**Time travel not available!** 🕰️\nCannot request leave for past dates.",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/3o7abBphHJngINCHio/giphy.gif")
                error_embed.add_field(name="💡 Tip", value="Please select a future date!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            user_id = str(interaction.user.id)
            days = (end_dt - start_dt).days + 1
            
            # Check leave balance before creating request
            leave_balance = get_or_create_user_leave_balance(session, user_id, start_dt.year)
            
            # Allow LWP/Comp Off even if no paid leaves
            allow_without_balance = leave_type in ['lwp', 'comp_off']
            
            if not allow_without_balance and not leave_balance.can_apply_leave(leave_type, days):
                error_embed = discord.Embed(
                    title="⚠️ Insufficient Leave Balance",
                    description=f"**Sorry!** You don't have enough {leave_type.replace('_', ' ').title()} days available. 📊",
                    color=LEAVE_VISUALS['error_color']
                )
                
                # Show specific leave type balance
                if leave_type == 'earned_leave':
                    if not leave_balance.probation_completed:
                        error_embed.add_field(
                            name="🚫 Probation Status", 
                            value="Earned Leave is only available after probation completion.", 
                            inline=False
                        )
                    else:
                        error_embed.add_field(
                            name="📊 Earned Leave Status", 
                            value=f"```yaml\nAllocated: {leave_balance.earned_leaves_allocated} days\nCarried Forward: {leave_balance.earned_leaves_carried_forward} days\nUsed: {leave_balance.earned_leaves_used} days\nPending: {leave_balance.earned_leaves_pending} days\nAvailable: {leave_balance.earned_leaves_remaining} days\nRequested: {days} days```", 
                            inline=False
                        )
                elif leave_type == 'casual_leave':
                    error_embed.add_field(
                        name="📊 Casual Leave Status", 
                        value=f"```yaml\nAllocated: {leave_balance.casual_leaves_allocated} days\nUsed: {leave_balance.casual_leaves_used} days\nPending: {leave_balance.casual_leaves_pending} days\nAvailable: {leave_balance.casual_leaves_remaining} days\nRequested: {days} days```", 
                        inline=False
                    )
                elif leave_type == 'sick_leave':
                    error_embed.add_field(
                        name="📊 Sick Leave Status", 
                        value=f"```yaml\nAllocated: {leave_balance.sick_leaves_allocated} days\nUsed: {leave_balance.sick_leaves_used} days\nPending: {leave_balance.sick_leaves_pending} days\nAvailable: {leave_balance.sick_leaves_remaining} days\nRequested: {days} days```", 
                        inline=False
                    )
                elif leave_type == 'comp_off':
                    error_embed.add_field(
                        name="📊 Compensatory Off Status", 
                        value=f"```yaml\nAvailable: {leave_balance.comp_off_available} days\nUsed: {leave_balance.comp_off_used} days\nRemaining: {leave_balance.comp_off_remaining} days\nRequested: {days} days```", 
                        inline=False
                    )
                
                error_embed.add_field(
                    name="💡 What you can do", 
                    value="• Wait for pending requests to be processed\n• Request fewer days\n• Use Leave Without Pay (LWP)\n• Contact HR for special circumstances", 
                    inline=False
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            new_request = LeaveRequest(
                user_id=user_id,
                start_date=start_dt,
                end_date=end_dt,
                reason=reason,
                leave_type=leave_type,
                status="pending",
                created_at=datetime.utcnow()
            )
            
            session.add(new_request)
            
            # Update leave balance (add to pending) only for paid leaves
            if not allow_without_balance:
                update_leave_balance_on_request(session, user_id, leave_type, days, start_dt.year)
            
            session.commit()
            embed = create_leave_status_embed(start_date, end_date, reason, days, "pending")
            
            # Add user info
            embed.set_author(name=f"✨ {interaction.user.name}'s Leave Request", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            await interaction.response.send_message(embed=embed)
            
        except ValueError:
            error_embed = discord.Embed(
                title="❌ Date Format Error",
                description="**Invalid date format!** 📅\nPlease use the format: **YYYY-MM-DD**",
                color=LEAVE_VISUALS['error_color']
            )
            error_embed.add_field(
                name="✅ Example", 
                value="```\n2024-12-25 (Christmas Day)```", 
                inline=False
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)
        except Exception as e:
            logger.error(f"Error creating leave request: {e}")
            error_embed = discord.Embed(
                title="💥 Oops! Something went wrong",
                description="Failed to submit your leave request! 🔄\n*Please try again in a moment.*",
                color=LEAVE_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="leave_balance", description="Check your current leave balance")
    async def leave_balance(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            user_id = str(interaction.user.id)
            
            # Get current year balance
            current_year = datetime.now().year
            balance = get_or_create_user_leave_balance(session, user_id, current_year)
            
            embed = discord.Embed(
                title="📊 Your Leave Balance",
                description=f"**Leave status for {current_year}** ✨",
                color=LEAVE_VISUALS['info_color']
            )
            
            embed.set_author(name=f"🏖️ {interaction.user.name}'s Leave Balance", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Create a visual progress bar for used leaves
            used_percentage = (balance.leaves_used / balance.total_leaves_allocated) * 100
            progress_bar = "█" * int(used_percentage / 10) + "░" * (10 - int(used_percentage / 10))
            
            embed.add_field(
                name="📈 Leave Usage Progress", 
                value=f"```\n{progress_bar} {used_percentage:.1f}%\n{balance.leaves_used}/{balance.total_leaves_allocated} days used```", 
                inline=False
            )
            
            embed.add_field(
                name="✅ Total Allocated", 
                value=f"```yaml\n{balance.total_leaves_allocated} days```", 
                inline=True
            )
            embed.add_field(
                name="🔴 Used", 
                value=f"```yaml\n{balance.leaves_used} days```", 
                inline=True
            )
            embed.add_field(
                name="🟡 Pending", 
                value=f"```yaml\n{balance.leaves_pending} days```", 
                inline=True
            )
            embed.add_field(
                name="🟢 Available", 
                value=f"```yaml\n{balance.leaves_remaining} days```", 
                inline=True
            )
            
            # Add some motivational text based on balance
            if balance.leaves_remaining > 15:
                motivation = "🌟 Plenty of leave days available! Plan that vacation!"
            elif balance.leaves_remaining > 5:
                motivation = "👍 Good balance remaining. Time to plan some time off?"
            elif balance.leaves_remaining > 0:
                motivation = "⚠️ Running low on leave days. Use them wisely!"
            else:
                motivation = "🚨 No leave days remaining. Wait for approved requests or next year."
            
            embed.add_field(name="💡 Status", value=motivation, inline=False)
            
            embed.set_footer(text="Use /request_leave to submit a new request! 🏖️")
            embed.set_image(url=LEAVE_VISUALS['calendar_gif'])
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching leave balance: {e}")
            error_embed = discord.Embed(
                title="❌ Cannot Load Leave Balance",
                description="Couldn't fetch your leave balance right now! 🔄",
                color=LEAVE_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="my_leaves", description="View your leave requests")
    async def my_leaves(self, interaction: discord.Interaction):
        try:
            session = get_db_session()
            leaves = session.query(LeaveRequest).filter_by(user_id=str(interaction.user.id)).order_by(LeaveRequest.created_at.desc()).limit(10).all()
            
            if not leaves:
                embed = discord.Embed(
                    title="📋 Your Leave History",
                    description="**No leave requests yet!** 🌴\n*When you're ready for a break, just use `/request_leave`!*",
                    color=LEAVE_VISUALS['info_color']
                )
                embed.set_image(url=LEAVE_VISUALS['vacation_gif'])
                embed.add_field(
                    name="💡 Getting Started", 
                    value="Use `/request_leave` to submit your first request!", 
                    inline=False
                )
                embed.set_footer(text="Everyone needs a vacation! 🏖️")
            else:
                embed = discord.Embed(
                    title="📋 Your Leave History",
                    description=f"**Showing your recent requests** ✨\n*Total requests: {len(leaves)}*",
                    color=LEAVE_VISUALS['info_color']
                )
                embed.set_author(name=f"🏖️ {interaction.user.name}'s Leave History", icon_url=interaction.user.display_avatar.url)
                embed.set_thumbnail(url=interaction.user.display_avatar.url)
                
                for i, leave in enumerate(leaves[:5], 1):  # Show only 5 most recent
                    status_emojis = {"pending": "⏳", "approved": "✅", "rejected": "❌"}
                    status_colors = {"pending": "🟡", "approved": "🟢", "rejected": "🔴"}
                    
                    status_emoji = status_emojis.get(leave.status, "❓")
                    status_color = status_colors.get(leave.status, "⚪")
                    days = (leave.end_date - leave.start_date).days + 1
                    
                    embed.add_field(
                        name=f"{status_emoji} Request #{i} - {status_color} {leave.status.title()}",
                        value=f"```yaml\n📅 {leave.start_date.strftime('%Y-%m-%d')} → {leave.end_date.strftime('%Y-%m-%d')}\n📊 Duration: {days} day{'s' if days != 1 else ''}\n📝 Reason: {leave.reason[:50]}{'...' if len(leave.reason) > 50 else ''}```",
                        inline=False
                    )
                
                embed.set_image(url=LEAVE_VISUALS['background_image'])
                embed.set_footer(text="Pro tip: Plan your leaves in advance for better approval chances! 📅")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching leaves: {e}")
            error_embed = discord.Embed(
                title="❌ Cannot Load Leave History",
                description="Couldn't fetch your leave history right now! 🔄",
                color=LEAVE_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="pending_leaves", description="View all pending leave requests (HR only)")
    async def pending_leaves(self, interaction: discord.Interaction):
        try:
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to view pending leave requests!",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            pending_requests = session.query(LeaveRequest).filter_by(status="pending").order_by(LeaveRequest.created_at).all()
            
            if not pending_requests:
                embed = discord.Embed(
                    title="✅ All Caught Up!",
                    description="**No pending leave requests!** 🎉\n*Everyone's requests are handled!*",
                    color=LEAVE_VISUALS['success_color']
                )
                embed.set_image(url=LEAVE_VISUALS['approved_gif'])
                embed.set_footer(text="Great job staying on top of approvals! 👏")
            else:
                embed = discord.Embed(
                    title="📋 Pending Leave Requests",
                    description=f"**{len(pending_requests)} request{'s' if len(pending_requests) != 1 else ''} awaiting approval** ⏳",
                    color=LEAVE_VISUALS['pending_color']
                )
                embed.set_image(url=LEAVE_VISUALS['pending_gif'])
                
                for i, request in enumerate(pending_requests[:10], 1):  # Show only first 10
                    try:
                        user = await self.bot.fetch_user(int(request.user_id))
                        days = (request.end_date - request.start_date).days + 1
                        
                        embed.add_field(
                            name=f"📋 Request #{request.id} - {user.name}",
                            value=f"```yaml\n📅 Dates: {request.start_date.strftime('%Y-%m-%d')} → {request.end_date.strftime('%Y-%m-%d')}\n📊 Duration: {days} day{'s' if days != 1 else ''}\n📝 Reason: {request.reason[:80]}{'...' if len(request.reason) > 80 else ''}```\n**Actions:** `/approve_leave {request.id}` or `/reject_leave {request.id}`",
                            inline=False
                        )
                    except:
                        embed.add_field(
                            name=f"📋 Request #{request.id} - Unknown User",
                            value=f"```yaml\nUser ID: {request.user_id}\nDates: {request.start_date.strftime('%Y-%m-%d')} → {request.end_date.strftime('%Y-%m-%d')}```",
                            inline=False
                        )
                
                if len(pending_requests) > 10:
                    embed.set_footer(text=f"Showing 10 of {len(pending_requests)} pending requests")
                else:
                    embed.set_footer(text="Use /approve_leave <ID> or /reject_leave <ID> to take action!")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            
        except Exception as e:
            logger.error(f"Error fetching pending leaves: {e}")
            error_embed = discord.Embed(
                title="❌ Cannot Load Pending Requests",
                description="Couldn't fetch pending leave requests right now! 🔄",
                color=LEAVE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="approve_leave", description="Approve a leave request (HR only)")
    @app_commands.describe(request_id="ID of the leave request to approve")
    async def approve_leave(self, interaction: discord.Interaction, request_id: int):
        try:
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to approve leave requests!",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            leave_request = session.query(LeaveRequest).filter_by(id=request_id).first()
            
            if not leave_request:
                error_embed = discord.Embed(
                    title="❌ Request Not Found",
                    description=f"No leave request found with ID: **{request_id}**",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.add_field(name="💡 Tip", value="Use `/pending_leaves` to see all pending requests!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if leave_request.status != "pending":
                error_embed = discord.Embed(
                    title="⚠️ Already Processed",
                    description=f"This request is already **{leave_request.status}**!",
                    color=LEAVE_VISUALS['error_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Approve the request
            leave_request.status = "approved"
            leave_request.approved_by = str(interaction.user.id)
            leave_request.updated_at = datetime.utcnow()
            
            # Update leave balance - move from pending to used
            days = leave_request.get_duration_days()
            leave_year = leave_request.start_date.year
            update_leave_balance_on_approval(session, leave_request.user_id, days, leave_year)
            
            session.commit()
            
            # Create approval embed
            days = (leave_request.end_date - leave_request.start_date).days + 1
            embed = create_leave_status_embed(
                leave_request.start_date.strftime('%Y-%m-%d'),
                leave_request.end_date.strftime('%Y-%m-%d'),
                leave_request.reason,
                days,
                "approved"
            )
            
            embed.add_field(
                name="✅ Approved By", 
                value=f"**{interaction.user.name}**\n*{datetime.now().strftime('%Y-%m-%d %H:%M')}*", 
                inline=True
            )
            
            # Try to notify the user
            try:
                user = await self.bot.fetch_user(int(leave_request.user_id))
                embed.set_author(name=f"🎉 {user.name}'s Leave Approved!", icon_url=user.display_avatar.url)
                
                # Send DM to user
                dm_embed = discord.Embed(
                    title="🎉 Leave Request Approved!",
                    description=f"**Great news!** Your leave request has been approved by {interaction.user.name}! ✨",
                    color=LEAVE_VISUALS['success_color']
                )
                dm_embed.add_field(name="📅 Dates", value=f"{leave_request.start_date.strftime('%Y-%m-%d')} → {leave_request.end_date.strftime('%Y-%m-%d')}", inline=True)
                dm_embed.add_field(name="📊 Duration", value=f"{days} day{'s' if days != 1 else ''}", inline=True)
                dm_embed.add_field(name="📝 Reason", value=leave_request.reason, inline=False)
                dm_embed.set_image(url=LEAVE_VISUALS['approved_gif'])
                dm_embed.set_footer(text="Enjoy your time off! 🌟")
                
                await user.send(embed=dm_embed)
                embed.set_footer(text=f"✅ {user.name} has been notified via DM!")
                
            except Exception as e:
                logger.error(f"Failed to notify user about approval: {e}")
                embed.set_footer(text="⚠️ Couldn't notify user - please inform them manually")
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error approving leave: {e}")
            error_embed = discord.Embed(
                title="❌ Approval Failed",
                description="Failed to approve the leave request! 🔄",
                color=LEAVE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="reject_leave", description="Reject a leave request (HR only)")
    @app_commands.describe(
        request_id="ID of the leave request to reject",
        reason="Reason for rejection (optional)"
    )
    async def reject_leave(self, interaction: discord.Interaction, request_id: int, reason: str = "No reason provided"):
        try:
            if not is_hr_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="You don't have permission to reject leave requests!",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            leave_request = session.query(LeaveRequest).filter_by(id=request_id).first()
            
            if not leave_request:
                error_embed = discord.Embed(
                    title="❌ Request Not Found",
                    description=f"No leave request found with ID: **{request_id}**",
                    color=LEAVE_VISUALS['error_color']
                )
                error_embed.add_field(name="💡 Tip", value="Use `/pending_leaves` to see all pending requests!", inline=False)
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if leave_request.status != "pending":
                error_embed = discord.Embed(
                    title="⚠️ Already Processed",
                    description=f"This request is already **{leave_request.status}**!",
                    color=LEAVE_VISUALS['error_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Reject the request
            leave_request.status = "rejected"
            leave_request.approved_by = str(interaction.user.id)
            leave_request.rejection_reason = reason
            leave_request.updated_at = datetime.utcnow()
            
            # Update leave balance - remove from pending
            days = leave_request.get_duration_days()
            leave_year = leave_request.start_date.year
            update_leave_balance_on_rejection(session, leave_request.user_id, days, leave_year)
            
            session.commit()
            
            # Create rejection embed
            days = (leave_request.end_date - leave_request.start_date).days + 1
            embed = create_leave_status_embed(
                leave_request.start_date.strftime('%Y-%m-%d'),
                leave_request.end_date.strftime('%Y-%m-%d'),
                leave_request.reason,
                days,
                "rejected"
            )
            
            embed.add_field(
                name="❌ Rejected By", 
                value=f"**{interaction.user.name}**\n*{datetime.now().strftime('%Y-%m-%d %H:%M')}*", 
                inline=True
            )
            
            embed.add_field(
                name="📝 Rejection Reason", 
                value=f"```\n{reason}```", 
                inline=False
            )
            
            # Try to notify the user
            try:
                user = await self.bot.fetch_user(int(leave_request.user_id))
                embed.set_author(name=f"😔 {user.name}'s Leave Rejected", icon_url=user.display_avatar.url)
                
                # Send DM to user
                dm_embed = discord.Embed(
                    title="😔 Leave Request Not Approved",
                    description=f"Your leave request couldn't be approved at this time.",
                    color=LEAVE_VISUALS['error_color']
                )
                dm_embed.add_field(name="📅 Dates", value=f"{leave_request.start_date.strftime('%Y-%m-%d')} → {leave_request.end_date.strftime('%Y-%m-%d')}", inline=True)
                dm_embed.add_field(name="📊 Duration", value=f"{days} day{'s' if days != 1 else ''}", inline=True)
                dm_embed.add_field(name="📝 Your Reason", value=leave_request.reason, inline=False)
                dm_embed.add_field(name="❌ Rejection Reason", value=reason, inline=False)
                dm_embed.add_field(name="👤 Reviewed By", value=interaction.user.name, inline=True)
                dm_embed.set_image(url=LEAVE_VISUALS['rejected_gif'])
                dm_embed.set_footer(text="Feel free to discuss this with your manager or submit a new request! 💬")
                
                await user.send(embed=dm_embed)
                embed.set_footer(text=f"✅ {user.name} has been notified via DM!")
                
            except Exception as e:
                logger.error(f"Failed to notify user about rejection: {e}")
                embed.set_footer(text="⚠️ Couldn't notify user - please inform them manually")
            
            await interaction.response.send_message(embed=embed)
            
        except Exception as e:
            logger.error(f"Error rejecting leave: {e}")
            error_embed = discord.Embed(
                title="❌ Rejection Failed",
                description="Failed to reject the leave request! 🔄",
                color=LEAVE_VISUALS['error_color']
            )
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(LeaveManagementSystem(bot)) 
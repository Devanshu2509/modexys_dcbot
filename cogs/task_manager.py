import discord
from discord import app_commands
from discord.ext import commands
from models.database import Task, UserPoints, get_db_session
from datetime import datetime, timedelta
import logging
import os
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

TASK_VISUALS = {
    'create_gif': 'https://media.giphy.com/media/3o7abKhOpu0NwenH3O/giphy.gif',  # Welcome/new task GIF
    'update_gif': 'https://media.giphy.com/media/35HTaxVJWzp2QOShct/giphy.gif',  # Update/success GIF
    'complete_gif': 'https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif',  # Completion celebration GIF
    'assign_gif': 'https://media.giphy.com/media/l0HlBO7eyXzSZkJri/giphy.gif',  # Assignment/document GIF
    'productivity_image': 'https://images.unsplash.com/photo-1611224923853-80b023f02d71?w=800&h=400&fit=crop',
    'success_color': 0x27AE60,  # Green
    'info_color': 0x3498DB,     # Blue
    'warning_color': 0xF39C12,  # Orange
    'error_color': 0xE74C3C,    # Red
    'create_color': 0x2ECC71,   # Light Green
    'update_color': 0x3498DB,   # Blue
    'complete_color': 0x9B59B6, # Purple
}

STATUS_INFO = {
    'pending': {'emoji': '⏳', 'color': 0x95A5A6, 'name': 'Pending'},
    'in_progress': {'emoji': '🔄', 'color': 0x3498DB, 'name': 'In Progress'},
    'completed': {'emoji': '✅', 'color': 0x27AE60, 'name': 'Completed'},
    'cancelled': {'emoji': '❌', 'color': 0xE74C3C, 'name': 'Cancelled'},
    'overdue': {'emoji': '⚠️', 'color': 0xE67E22, 'name': 'Overdue'}
}

PRIORITY_LEVELS = {
    'low': {'emoji': '🔽', 'color': 0x27AE60, 'name': 'Low Priority'},
    'medium': {'emoji': '➡️', 'color': 0xF39C12, 'name': 'Medium Priority'},
    'high': {'emoji': '🔼', 'color': 0xE74C3C, 'name': 'High Priority'}
}

def get_admin_role_id():
    try:
        admin_role_id = os.getenv('ADMIN_ROLE_ID')
        if admin_role_id and admin_role_id.isdigit():
            return int(admin_role_id)
        return None
    except (ValueError, TypeError):
        return None

def get_manager_role_id():
    try:
        manager_role_id = os.getenv('MANAGER_ROLE_ID')
        if manager_role_id and manager_role_id.isdigit():
            return int(manager_role_id)
        return None
    except (ValueError, TypeError):
        return None

def is_authorized_user(user) -> bool:
    admin_role_id = get_admin_role_id()
    manager_role_id = get_manager_role_id()
    
    user_roles = [role.id for role in user.roles]
    
    if admin_role_id and admin_role_id in user_roles:
        return True
    if manager_role_id and manager_role_id in user_roles:
        return True
    
    return False

def format_time_remaining(deadline):
    now = datetime.utcnow()
    if deadline < now:
        return "⚠️ Overdue"
    
    delta = deadline - now
    days = delta.days
    hours = delta.seconds // 3600
    minutes = (delta.seconds % 3600) // 60
    
    if days > 0:
        return f"⏰ {days}d {hours}h remaining"
    elif hours > 0:
        return f"⏰ {hours}h {minutes}m remaining"
    else:
        return f"⏰ {minutes}m remaining"

class TaskManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _get_or_create_user_points(self, session, user_id: str) -> UserPoints:
        user_points = session.query(UserPoints).filter_by(user_id=user_id).first()
        if not user_points:
            user_points = UserPoints(user_id=user_id)
            session.add(user_points)
            session.commit()
        return user_points

    async def _award_task_points(self, session, user_id: str, points: int, task_id: int) -> tuple:
        try:
            user_points = await self._get_or_create_user_points(session, user_id)
            
            old_level = (user_points.points // 100) + 1
            user_points.points += points
            new_level = (user_points.points // 100) + 1
            
            session.commit()
            
            logger.info(f"Awarded {points} points to user {user_id} for completing task {task_id}")
            return old_level, new_level
        except Exception as e:
            logger.error(f"Error awarding points: {e}")
            return 1, 1  # Return default levels on error

    def create_task_embed(self, task, show_description=True):
        current_time = datetime.utcnow()
        status = task.status
        if status != 'completed' and task.deadline and task.deadline < current_time:
            status = 'overdue'
        
        status_info = STATUS_INFO.get(status, STATUS_INFO['pending'])
        
        # Get project name
        project_name = "Unknown Project"
        if hasattr(task, 'project') and task.project:
            project_name = task.project.name
        elif hasattr(task, 'project_id') and task.project_id:
            # Fetch project name if not loaded
            session = get_db_session()
            try:
                from models.database import Project
                project = session.query(Project).filter_by(id=task.project_id).first()
                if project:
                    project_name = project.name
            finally:
                session.close()
        
        embed = discord.Embed(
            title=f"{status_info['emoji']} Task #{task.id}: {task.title}",
            description=f"**Project: {project_name}** 📋\n*Professional task tracking and assignment*",
            color=status_info['color'],
            timestamp=task.deadline if task.deadline else datetime.utcnow()
        )
        
        priority = getattr(task, 'priority', 'medium')
        priority_info = PRIORITY_LEVELS.get(priority, PRIORITY_LEVELS['medium'])
        embed.add_field(
            name="🎯 Priority Level",
            value=f"{priority_info['emoji']} **{priority_info['name']}**",
            inline=True
        )
        
        if task.deadline:
            time_remaining = format_time_remaining(task.deadline)
            embed.add_field(
                name="📊 Current Status",
                value=f"```yaml\n{status_info['name']}\n{time_remaining}```",
                inline=True
            )
        else:
            embed.add_field(
                name="📊 Current Status",
                value=f"```yaml\n{status_info['name']}\nNo deadline set```",
                inline=True
            )
        
        embed.add_field(
            name="🏆 Reward Points",
            value=f"```yaml\n{task.points} points```",
            inline=True
        )
        
        if show_description and task.description:
            embed.add_field(
                name="📝 Task Description",
                value=f"```\n{task.description[:500] + ('...' if len(task.description) > 500 else '')}```",
                inline=False
            )
        
        embed.set_footer(text="💼 Task Management System • Use /update_task to change status")
        
        return embed

    @app_commands.command(name="create_task", description="Create a new task with professional assignment (Manager/Admin only)")
    @app_commands.describe(
        project_id="Project ID to attach this task to",
        assignee="Team member to assign the task to",
        title="Clear and descriptive task title",
        description="Detailed task description with requirements",
        deadline="Task deadline in YYYY-MM-DD HH:MM format",
        priority="Task priority level for scheduling"
    )
    @app_commands.choices(priority=[
        app_commands.Choice(name="🔼 High Priority", value="high"),
        app_commands.Choice(name="➡️ Medium Priority", value="medium"),
        app_commands.Choice(name="🔽 Low Priority", value="low"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def create_task(
        self, 
        interaction: discord.Interaction, 
        project_id: int,
        assignee: discord.Member, 
        title: str, 
        description: str, 
        deadline: str, 
        priority: str = "medium"
    ):
        try:
            if not is_authorized_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="**You don't have permission to create tasks!** 🚫\n*Only Managers and Administrators can create tasks.*",
                    color=TASK_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="🔑 Required Permissions", 
                    value="• Manager Role\n• Administrator Role", 
                    inline=False
                )
                error_embed.set_footer(text="Contact your administrator for role assignment!")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            try:
                deadline_dt = datetime.strptime(deadline, "%Y-%m-%d %H:%M")
                
                if deadline_dt < datetime.utcnow():
                    error_embed = discord.Embed(
                        title="⚠️ Invalid Deadline",
                        description="**Task deadline cannot be in the past!** 📅\n*Please set a future date and time.*",
                        color=TASK_VISUALS['warning_color']
                    )
                    error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                    await interaction.response.send_message(embed=error_embed, ephemeral=True)
                    return
                    
            except ValueError:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Format",
                    description="**Please use YYYY-MM-DD HH:MM format!** 📅\n*Example: 2024-03-20 15:00*",
                    color=TASK_VISUALS['error_color']
                )
                error_embed.add_field(
                    name="✅ Correct Format Examples", 
                    value="```yaml\n2024-03-20 15:00  # March 20, 2024 at 3:00 PM\n2024-12-31 23:59  # December 31, 2024 at 11:59 PM\n2024-06-15 09:30  # June 15, 2024 at 9:30 AM```", 
                    inline=False
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            if len(title) < 5:
                error_embed = discord.Embed(
                    title="⚠️ Title Too Short",
                    description="**Task title must be at least 5 characters!** ✏️\n*Please provide a more descriptive title.*",
                    color=TASK_VISUALS['warning_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
                
            if len(description) < 10:
                error_embed = discord.Embed(
                    title="⚠️ Description Too Short",
                    description="**Task description must be at least 10 characters!** 📝\n*Please provide more details about the task.*",
                    color=TASK_VISUALS['warning_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            session = get_db_session()
            
            # Validate project exists and is active
            from models.database import Project
            project = session.query(Project).filter_by(id=project_id).first()
            if not project:
                error_embed = discord.Embed(
                    title="❌ Project Not Found",
                    description=f"**No project found with ID: #{project_id}**\n*Please check the project ID and try again.*",
                    color=TASK_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="💡 Tip", 
                    value="Use `/list_projects` to view all available projects with their IDs!", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if project.status not in ['planning', 'active']:
                error_embed = discord.Embed(
                    title="⚠️ Project Not Available",
                    description=f"**Project '{project.name}' is {project.status}!**\n*Tasks can only be added to active or planning projects.*",
                    color=TASK_VISUALS['warning_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            new_task = Task(
                title=title,
                description=description,
                deadline=deadline_dt,
                assigned_to=str(assignee.id),
                created_by=str(interaction.user.id),
                points=10,
                priority=priority,
                status='pending',
                project_id=project_id
            )
            
            session.add(new_task)
            session.commit()
            
            # Create web notification for the assignee
            try:
                from models.database import create_web_notification
                create_web_notification(
                    session=session,
                    user_id=str(assignee.id),
                    title=f"New Task Assigned: {title}",
                    message=f"You have been assigned a task in project {project.name}. Priority: {priority.title()}. Deadline: {deadline_dt.strftime('%B %d, %Y at %I:%M %p')}",
                    notification_type='task',
                    priority='high' if priority == 'high' else 'normal',
                    icon='📋',
                    color='blue',
                    action_url=f'/tasks',
                    action_text='View Tasks',
                    related_id=str(new_task.id)
                )
                logger.info(f"Created web notification for task assignment to user {assignee.id}")
            except Exception as e:
                logger.error(f"Failed to create web notification for task assignment: {e}")
            
            embed = discord.Embed(
                title="✨ Task Created Successfully!",
                description=f"**{title}** has been assigned to {assignee.mention}! 🎯\n*Professional task tracking activated*",
                color=TASK_VISUALS['create_color']
            )
            
            embed.set_author(name=f"🛠️ Created by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=assignee.display_avatar.url)
            
            priority_info = PRIORITY_LEVELS[priority]
            embed.add_field(
                name="📋 Task Information",
                value=f"**ID:** #{new_task.id}\n**Project:** {project.name}\n**Priority:** {priority_info['emoji']} {priority_info['name']}\n**Status:** ⏳ Pending",
                inline=True
            )
            
            embed.add_field(
                name="👥 Assignment Details",
                value=f"**Assignee:** {assignee.mention}\n**Manager:** {interaction.user.mention}\n**Points:** 🏆 {new_task.points}",
                inline=True
            )
            
            time_until_deadline = deadline_dt - datetime.utcnow()
            days_remaining = time_until_deadline.days
            embed.add_field(
                name="⏰ Timeline",
                value=f"**Deadline:** {deadline_dt.strftime('%B %d, %Y at %I:%M %p')}\n**Time Remaining:** {days_remaining} days\n**Created:** {datetime.utcnow().strftime('%B %d, %Y')}",
                inline=True
            )
            
            embed.add_field(
                name="📝 Task Description",
                value=f"```\n{description[:300] + ('...' if len(description) > 300 else '')}```",
                inline=False
            )
            
            embed.add_field(
                name="🚀 Next Steps",
                value="• Assignee will receive a detailed DM notification\n• Use `/update_task` to change status\n• Use `/my_tasks` to view all assigned tasks\n• Earn points upon completion!",
                inline=False
            )
            
            embed.set_image(url=TASK_VISUALS['create_gif'])
            embed.set_footer(text=f"Task ID: {new_task.id} • Created on {datetime.utcnow().strftime('%B %d, %Y at %I:%M %p')}")
            
            await interaction.response.send_message(embed=embed)
            
            try:
                dm_embed = discord.Embed(
                    title="📋 New Task Assignment!",
                    description=f"**You've been assigned a new task!** 🎯\n*Task management system notification*",
                    color=TASK_VISUALS['info_color']
                )
                
                dm_embed.set_author(name=f"Assigned by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
                dm_embed.set_thumbnail(url=assignee.display_avatar.url)
                
                dm_embed.add_field(
                    name="📝 Task Details",
                    value=f"**Title:** {title}\n**Priority:** {priority_info['emoji']} {priority_info['name']}\n**Deadline:** {deadline_dt.strftime('%B %d, %Y at %I:%M %p')}",
                    inline=False
                )
                
                dm_embed.add_field(
                    name="📋 Description",
                    value=f"```\n{description[:500] + ('...' if len(description) > 500 else '')}```",
                    inline=False
                )
                
                dm_embed.add_field(
                    name="🚀 Action Required",
                    value="• Use `/update_task " + str(new_task.id) + " in_progress` when you start\n• Use `/update_task " + str(new_task.id) + " completed` when finished\n• Contact your manager if you have questions\n• Complete on time to earn **" + str(new_task.points) + " points**! 🏆",
                    inline=False
                )
                
                dm_embed.set_image(url=TASK_VISUALS['assign_gif'])
                dm_embed.set_footer(text=f"Task ID: {new_task.id} • Manage your tasks with /my_tasks")
                
                await assignee.send(embed=dm_embed)
            except:
                pass  # User has DMs disabled

            logger.info(f"Task created: {title} assigned to {assignee.name} by {interaction.user.name}")

        except Exception as e:
            logger.error(f"Error creating task: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Task",
                description="**Something went wrong while creating the task!** 🔄\n*Please try again or contact support.*",
                color=TASK_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="update_task", description="Update a task's status with professional tracking")
    @app_commands.describe(
        task_id="ID of the task to update",
        status="New status for the task"
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="⏳ Pending", value="pending"),
        app_commands.Choice(name="🔄 In Progress", value="in_progress"),
        app_commands.Choice(name="✅ Completed", value="completed"),
        app_commands.Choice(name="❌ Cancelled", value="cancelled"),
    ])
    async def update_task(
        self, 
        interaction: discord.Interaction, 
        task_id: int, 
        status: str
    ):
        try:
            session = get_db_session()
            task = session.query(Task).filter_by(id=task_id).first()
            
            if not task:
                error_embed = discord.Embed(
                    title="❌ Task Not Found",
                    description=f"**No task found with ID: #{task_id}**\n*Please check the task ID and try again.*",
                    color=TASK_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="💡 Tip", 
                    value="Use `/my_tasks` to view all your assigned tasks with their IDs!", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            # Check if user is authorized to update this task
            user_id = str(interaction.user.id)
            if (task.assigned_to != user_id and 
                task.created_by != user_id and 
                not is_authorized_user(interaction.user)):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="**You can only update tasks assigned to you or tasks you created!** 🚫\n*Task access is restricted for security.*",
                    color=TASK_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="🔑 Access Permissions", 
                    value="• Tasks assigned to you\n• Tasks you created\n• Manager/Admin override", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            old_status = task.status
            task.status = status
            task.updated_at = datetime.utcnow()
            session.commit()
            
            # Create web notification for task status change
            try:
                from models.database import create_web_notification
                
                # Notify assignee if they didn't update it themselves
                if task.assigned_to != user_id:
                    create_web_notification(
                        session=session,
                        user_id=task.assigned_to,
                        title=f"Task Status Updated: {task.title}",
                        message=f"Your task status has been changed to '{status_info['name']}' by {interaction.user.name}",
                        notification_type='task',
                        priority='normal',
                        icon='🔄',
                        color='blue',
                        action_url=f'/tasks',
                        action_text='View Tasks',
                        related_id=str(task.id)
                    )
                
                # Notify creator if they didn't update it and it's different from assignee
                if task.created_by != user_id and task.created_by != task.assigned_to:
                    create_web_notification(
                        session=session,
                        user_id=task.created_by,
                        title=f"Task Status Updated: {task.title}",
                        message=f"Task status has been changed to '{status_info['name']}' by {interaction.user.name}",
                        notification_type='task',
                        priority='normal',
                        icon='📊',
                        color='green' if status == 'completed' else 'blue',
                        action_url=f'/tasks',
                        action_text='View Tasks',
                        related_id=str(task.id)
                    )
                    
                logger.info(f"Created web notifications for task status update for task {task.id}")
            except Exception as e:
                logger.error(f"Failed to create web notifications for task status update: {e}")
            
            # Award points if task is being completed and wasn't completed before
            points_awarded = False
            old_level = new_level = 1
            if status == 'completed' and old_status != 'completed':
                # Award points to the assignee (not the person updating if different)
                assignee_id = task.assigned_to
                old_level, new_level = await self._award_task_points(session, assignee_id, task.points, task.id)
                points_awarded = True
                logger.info(f"Awarded {task.points} points to {assignee_id} for completing task {task.id}")
            
            status_info = STATUS_INFO[status]
            embed = discord.Embed(
                title="✅ Task Status Updated Successfully!",
                description=f"**{task.title}** status has been updated! 🔄\n*Professional task tracking system*",
                color=status_info['color']
            )
            
            embed.set_author(name=f"🔄 Updated by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Task Information
            embed.add_field(
                name="📋 Task Details",
                value=f"**Title:** {task.title}\n**ID:** #{task.id}\n**Priority:** {PRIORITY_LEVELS[getattr(task, 'priority', 'medium')]['emoji']} {PRIORITY_LEVELS[getattr(task, 'priority', 'medium')]['name']}",
                inline=True
            )
            
            # Status Change Information
            old_status_info = STATUS_INFO[old_status]
            embed.add_field(
                name="📊 Status Update",
                value=f"```yaml\nFrom: {old_status_info['name']}\nTo:   {status_info['name']}\nTime: {datetime.utcnow().strftime('%I:%M %p')}```",
                inline=True
            )
            
            # Timeline and Points
            if task.deadline:
                time_remaining = format_time_remaining(task.deadline)
                embed.add_field(
                    name="⏰ Timeline",
                    value=f"**Deadline:** {task.deadline.strftime('%B %d, %Y')}\n**Status:** {time_remaining}\n**Points:** 🏆 {task.points}",
                    inline=True
                )
            
            if status == 'completed':
                if points_awarded:
                    embed.add_field(
                        name="🎉 Task Completed - Points Awarded!",
                        value=f"**Congratulations!** 🏆\n• **{task.points} points** have been added to your account!\n• Task marked as completed\n• Great job on finishing this task!\n• Current Level: **{new_level}** {'🆙' if new_level > old_level else ''}",
                        inline=False
                    )
                else:
                    embed.add_field(
                        name="🎉 Task Completed!",
                        value=f"**Task marked as completed!** ✅\n• This task was already completed previously\n• Great job on your work!",
                        inline=False
                    )
                embed.set_image(url=TASK_VISUALS['complete_gif'])
            else:
                embed.set_image(url=TASK_VISUALS['update_gif'])
            
            embed.set_footer(text=f"Task ID: {task.id} • Updated on {datetime.utcnow().strftime('%B %d, %Y at %I:%M %p')}")
            
            await interaction.response.send_message(embed=embed)
            
            # Send level up notification if applicable
            if points_awarded and new_level > old_level:
                try:
                    assignee = await self.bot.fetch_user(int(task.assigned_to))
                    level_up_embed = discord.Embed(
                        title="🎊 LEVEL UP ACHIEVEMENT!",
                        description=f"**🎉 Congratulations {assignee.mention}!**\n*You've leveled up by completing Task #{task.id}!*",
                        color=0x9B59B6  # Purple for level up
                    )
                    level_up_embed.add_field(
                        name="📈 Level Progress", 
                        value=f"**Level {old_level}** ➡️ **Level {new_level}**\n*Your hard work is paying off!*", 
                        inline=False
                    )
                    level_up_embed.set_image(url="https://media.giphy.com/media/g9582DNuQppxC/giphy.gif")
                    level_up_embed.set_footer(text="🚀 Keep completing tasks to level up even more!")
                    await interaction.followup.send(embed=level_up_embed)
                except:
                    pass
            
            # Notify task creator if different from updater
            if task.created_by != user_id:
                try:
                    creator = await self.bot.fetch_user(int(task.created_by))
                    notify_embed = discord.Embed(
                        title="📢 Task Status Update Notification",
                        description=f"**Task Update Alert** 🔔\n*One of your assigned tasks has been updated*",
                        color=status_info['color']
                    )
                    
                    notify_embed.set_author(name=f"Updated by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
                    
                    notify_embed.add_field(
                        name="📝 Task Information",
                        value=f"**Title:** {task.title}\n**ID:** #{task.id}",
                        inline=True
                    )
                    notify_embed.add_field(
                        name="📊 Status Change",
                        value=f"```yaml\n{old_status_info['name']} → {status_info['name']}```",
                        inline=True
                    )
                    notify_embed.add_field(
                        name="👤 Updated By",
                        value=interaction.user.mention,
                        inline=True
                    )
                    
                    if status == 'completed':
                        if points_awarded:
                            notify_embed.add_field(
                                name="🎉 Completion Alert",
                                value=f"**Task has been completed!** ✅\n*{interaction.user.name} has successfully finished this task and earned {task.points} points!*",
                                inline=False
                            )
                        else:
                            notify_embed.add_field(
                                name="🎉 Completion Alert",
                                value=f"**Task has been completed!** ✅\n*{interaction.user.name} has successfully finished this task.*",
                                inline=False
                            )
                    
                    notify_embed.set_footer(text="Task Management System • Stay updated on your assignments")
                    await creator.send(embed=notify_embed)
                except:
                    pass

            logger.info(f"Task {task_id} status updated from {old_status} to {status} by {interaction.user.name}")

        except Exception as e:
            logger.error(f"Error updating task: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Update Task",
                description="**Something went wrong while updating the task!** 🔄\n*Please try again or contact support.*",
                color=TASK_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="my_tasks", description="View your assigned tasks with professional dashboard")
    @app_commands.describe(status="Filter by task status (optional)")
    @app_commands.choices(status=[
        app_commands.Choice(name="📋 All Tasks", value="all"),
        app_commands.Choice(name="⏳ Pending", value="pending"),
        app_commands.Choice(name="🔄 In Progress", value="in_progress"),
        app_commands.Choice(name="✅ Completed", value="completed"),
        app_commands.Choice(name="⚠️ Overdue", value="overdue"),
    ])
    async def my_tasks(
        self, 
        interaction: discord.Interaction,
        status: str = "all"
    ):
        try:
            session = get_db_session()
            query = session.query(Task).filter_by(assigned_to=str(interaction.user.id))
            
            if status != "all":
                if status == "overdue":
                    # Get tasks that are overdue
                    query = query.filter(
                        Task.status != 'completed',
                        Task.deadline < datetime.utcnow()
                    )
                else:
                    query = query.filter_by(status=status)
            
            tasks = query.order_by(Task.deadline.asc()).all()
            
            if not tasks:
                embed = discord.Embed(
                    title="📋 Your Task Dashboard",
                    description=f"**No tasks found!** 🎉\n*{('You\'re all caught up!' if status == 'all' else f'No {status} tasks found.')}\n\nGreat job staying organized!*",
                    color=TASK_VISUALS['success_color']
                )
                embed.set_author(name=f"👤 {interaction.user.name}'s Tasks", icon_url=interaction.user.display_avatar.url)
                embed.set_thumbnail(url="https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif")
                
                embed.add_field(
                    name="🎯 Productivity Status",
                    value="```yaml\nAll tasks completed!\nYou're doing great!```",
                    inline=False
                )
                
                embed.set_image(url=TASK_VISUALS['complete_gif'])
                embed.set_footer(text="Use /my_tasks to check for new assignments • Keep up the excellent work!")
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Create main dashboard embed
            filter_text = f" ({status.title()})" if status != 'all' else ''
            embed = discord.Embed(
                title=f"📋 Your Task Dashboard{filter_text}",
                description=f"**Task Management Overview** 💼\n*Found {len(tasks)} task{'s' if len(tasks) != 1 else ''} • Professional tracking system*",
                color=TASK_VISUALS['info_color']
            )
            
            embed.set_author(name=f"👤 {interaction.user.name}'s Tasks", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Group tasks by status
            task_groups = {}
            overdue_count = 0
            
            # Get user's actual total points from gamification system
            user_points_record = session.query(UserPoints).filter_by(user_id=str(interaction.user.id)).first()
            actual_total_points = user_points_record.points if user_points_record else 0
            current_level = (actual_total_points // 100) + 1 if user_points_record else 1
            
            for task in tasks:
                current_time = datetime.utcnow()
                task_status = task.status
                if task_status != 'completed' and task.deadline and task.deadline < current_time:
                    task_status = 'overdue'
                    overdue_count += 1
                
                if task_status not in task_groups:
                    task_groups[task_status] = []
                task_groups[task_status].append(task)
            
            embed.add_field(
                name="📊 Task Statistics",
                value=f"```yaml\nTotal Tasks: {len(tasks)}\nCompleted:   {len(task_groups.get('completed', []))}\nIn Progress: {len(task_groups.get('in_progress', []))}\nOverdue:     {overdue_count}\nTotal Points: {actual_total_points:,}\nCurrent Level: {current_level}```",
                inline=True
            )
            
            completion_rate = (len(task_groups.get('completed', [])) / len(tasks)) * 100 if tasks else 0
            productivity_status = "🔥 Excellent" if completion_rate >= 80 else "📈 Good" if completion_rate >= 60 else "⚡ Needs Focus"
            
            embed.add_field(
                name="🎯 Productivity Insights",
                value=f"```yaml\nCompletion Rate: {completion_rate:.1f}%\nStatus: {productivity_status}\nRank: {('Top Performer' if completion_rate >= 90 else 'Great Work' if completion_rate >= 70 else 'Keep Going')}```",
                inline=True
            )
            
            for task_status, status_tasks in task_groups.items():
                status_info = STATUS_INFO.get(task_status, STATUS_INFO['pending'])
                task_list = ""
                
                for task in status_tasks[:3]:  # Limit to 3 tasks per group for readability
                    priority_emoji = PRIORITY_LEVELS[getattr(task, 'priority', 'medium')]['emoji']
                    if task.deadline:
                        time_info = format_time_remaining(task.deadline)
                    else:
                        time_info = "⭕ No deadline"
                    task_list += f"{priority_emoji} **#{task.id}** {task.title[:30] + ('...' if len(task.title) > 30 else '')}\n📅 {time_info}\n🏆 {task.points} points\n\n"
                
                if len(status_tasks) > 3:
                    task_list += f"*📋 ... and {len(status_tasks) - 3} more tasks*\n"
                
                embed.add_field(
                    name=f"{status_info['emoji']} {status_info['name']} ({len(status_tasks)})",
                    value=task_list or "No tasks",
                    inline=len(task_groups) <= 2
                )
            
            # Add action guidance
            if overdue_count > 0:
                embed.add_field(
                    name="⚠️ Action Required",
                    value=f"You have **{overdue_count} overdue task{'s' if overdue_count != 1 else ''}**!\nUpdate them with `/update_task` to stay on track.",
                    inline=False
                )
            elif len(task_groups.get('pending', [])) > 0:
                embed.add_field(
                    name="🚀 Ready to Start",
                    value=f"You have **{len(task_groups.get('pending', []))} pending task{'s' if len(task_groups.get('pending', [])) != 1 else ''}**!\nUse `/update_task <id> in_progress` to begin working.",
                    inline=False
                )
            
            embed.set_image(url=TASK_VISUALS['productivity_image'])
            embed.set_footer(text="💡 Use /update_task <id> <status> to update • /help for more commands")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error listing user tasks: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Load Task Dashboard",
                description="**Something went wrong while loading your tasks!** 🔄\n*Please try again or contact support.*",
                color=TASK_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(TaskManager(bot)) 
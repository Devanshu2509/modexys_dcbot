import discord
from discord import app_commands
from discord.ext import commands
from models.database import Project, get_db_session
from datetime import datetime
import logging
import os

logger = logging.getLogger(__name__)

PROJECT_VISUALS = {
    'create_gif': 'https://media.giphy.com/media/3oEjHChKVxgKFLM2bK/giphy.gif',  # Project creation/planning GIF
    'update_gif': 'https://media.giphy.com/media/35HTaxVJWzp2QOShct/giphy.gif',  # Update/success GIF
    'complete_gif': 'https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif',  # Project completion celebration
    'progress_gif': 'https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif',  # Progress/timeline GIF
    'management_image': 'https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800&h=400&fit=crop',
    'success_color': 0x27AE60,  # Green
    'info_color': 0x3498DB,     # Blue
    'warning_color': 0xF39C12,  # Orange
    'error_color': 0xE74C3C,    # Red
    'create_color': 0x2ECC71,   # Light Green
    'update_color': 0x3498DB,   # Blue
    'complete_color': 0x9B59B6, # Purple
}

PROJECT_STATUS_INFO = {
    'active': {'emoji': '🚀', 'color': 0x27AE60, 'name': 'Active Project'},
    'on_hold': {'emoji': '⏸️', 'color': 0xF39C12, 'name': 'On Hold'},
    'completed': {'emoji': '✅', 'color': 0x9B59B6, 'name': 'Completed'},
    'cancelled': {'emoji': '❌', 'color': 0xE74C3C, 'name': 'Cancelled'}
}

def get_admin_role_id():
    """Safely get admin role ID from environment variable"""
    try:
        admin_role_id = os.getenv('ADMIN_ROLE_ID')
        if admin_role_id and admin_role_id.isdigit():
            return int(admin_role_id)
        return None
    except (ValueError, TypeError):
        return None

def get_manager_role_id():
    """Safely get manager role ID from environment variable"""
    try:
        manager_role_id = os.getenv('MANAGER_ROLE_ID')
        if manager_role_id and manager_role_id.isdigit():
            return int(manager_role_id)
        return None
    except (ValueError, TypeError):
        return None

def is_authorized_user(user) -> bool:
    """Check if user has manager or admin role"""
    admin_role_id = get_admin_role_id()
    manager_role_id = get_manager_role_id()
    
    user_roles = [role.id for role in user.roles]
    
    # Check if user has admin or manager role
    if admin_role_id and admin_role_id in user_roles:
        return True
    if manager_role_id and manager_role_id in user_roles:
        return True
    
    return False

def format_project_duration(start_date, end_date):
    """Format project duration with enhanced display"""
    if not start_date or not end_date:
        return "⭕ Duration not set"
    
    today = datetime.utcnow().date()
    project_start = start_date.date() if isinstance(start_date, datetime) else start_date
    project_end = end_date.date() if isinstance(end_date, datetime) else end_date
    
    total_days = (project_end - project_start).days
    
    if project_end < today:
        return f"🔚 Completed ({total_days} days total)"
    elif project_start > today:
        days_until_start = (project_start - today).days
        return f"⏳ Starts in {days_until_start} days ({total_days} days total)"
    else:
        days_remaining = (project_end - today).days
        return f"🔥 {days_remaining} days remaining ({total_days} days total)"

class ProjectTracker(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def create_project_embed(self, project, include_description=True):
        """Create a standardized project embed with professional styling"""
        status_info = PROJECT_STATUS_INFO.get(project.status, PROJECT_STATUS_INFO['active'])
        
        embed = discord.Embed(
            title=f"{status_info['emoji']} Project #{project.id}: {project.name}",
            description=f"**Project Management System** 📊\n*Professional project tracking and oversight*",
            color=status_info['color'],
            timestamp=project.end_date if project.end_date else datetime.utcnow()
        )
        
        # Status and timeline information
        duration_info = format_project_duration(project.start_date, project.end_date)
        embed.add_field(
            name="📊 Project Status",
            value=f"```yaml\n{status_info['name']}\n{duration_info}```",
            inline=True
        )
        
        # Timeline details
        if project.start_date and project.end_date:
            embed.add_field(
                name="📅 Timeline",
                value=f"**Start:** {project.start_date.strftime('%B %d, %Y')}\n**End:** {project.end_date.strftime('%B %d, %Y')}\n**Duration:** {(project.end_date - project.start_date).days} days",
                inline=True
            )
        
        # Project ID and tracking
        embed.add_field(
            name="🔍 Project Info",
            value=f"**ID:** #{project.id}\n**Created:** {project.created_at.strftime('%B %d, %Y')}\n**Updated:** {project.updated_at.strftime('%B %d, %Y')}",
            inline=True
        )
        
        # Description if requested
        if include_description and project.description:
            embed.add_field(
                name="📝 Project Description",
                value=f"```\n{project.description[:400] + ('...' if len(project.description) > 400 else '')}```",
                inline=False
            )
        
        embed.set_footer(text="📊 Project Management System • Use /update_project to change status")
        return embed

    @app_commands.command(name="create_project", description="Create a new project with professional tracking (Manager/Admin only)")
    @app_commands.describe(
        name="Clear and descriptive project name",
        description="Detailed project description and objectives",
        start_date="Project start date in YYYY-MM-DD format",
        end_date="Project end date in YYYY-MM-DD format"
    )
    @app_commands.default_permissions(administrator=True)
    async def create_project(
        self, 
        interaction: discord.Interaction, 
        name: str, 
        description: str, 
        start_date: str, 
        end_date: str
    ):
        try:
            # Check authorization with enhanced error message
            if not is_authorized_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="**You don't have permission to create projects!** 🚫\n*Only Managers and Administrators can create projects.*",
                    color=PROJECT_VISUALS['error_color']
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
            
            # Parse dates with enhanced validation
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
            except ValueError:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Format",
                    description="**Please use YYYY-MM-DD format for dates!** 📅\n*Example: 2024-03-20*",
                    color=PROJECT_VISUALS['error_color']
                )
                error_embed.add_field(
                    name="✅ Correct Format Examples", 
                    value="```yaml\n2024-03-20  # March 20, 2024\n2024-12-31  # December 31, 2024\n2024-06-15  # June 15, 2024```", 
                    inline=False
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            if start_dt >= end_dt:
                error_embed = discord.Embed(
                    title="❌ Invalid Date Range",
                    description="**End date must be after start date!** 📅\n*Please check your timeline and try again.*",
                    color=PROJECT_VISUALS['warning_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/l2JdU2t5y9fBwdqPC/giphy.gif")
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return

            # Validate name and description lengths
            if len(name) < 3:
                error_embed = discord.Embed(
                    title="⚠️ Name Too Short",
                    description="**Project name must be at least 3 characters!** ✏️\n*Please provide a more descriptive name.*",
                    color=PROJECT_VISUALS['warning_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
                
            if len(description) < 10:
                error_embed = discord.Embed(
                    title="⚠️ Description Too Short",
                    description="**Project description must be at least 10 characters!** 📝\n*Please provide more details about the project.*",
                    color=PROJECT_VISUALS['warning_color']
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            new_project = Project(
                name=name,
                description=description,
                start_date=start_dt,
                end_date=end_dt,
                status="active"
            )
            
            session.add(new_project)
            session.commit()
            
            # Create beautiful project creation confirmation
            embed = discord.Embed(
                title="✨ Project Created Successfully!",
                description=f"**{name}** has been added to the project management system! 🚀\n*Professional project tracking activated*",
                color=PROJECT_VISUALS['create_color']
            )
            
            embed.set_author(name=f"🛠️ Created by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Project Information Section
            duration = (end_dt - start_dt).days
            embed.add_field(
                name="📋 Project Information",
                value=f"**ID:** #{new_project.id}\n**Status:** 🚀 Active Project\n**Duration:** {duration} days",
                inline=True
            )
            
            # Timeline Information
            embed.add_field(
                name="📅 Project Timeline",
                value=f"**Start Date:** {start_dt.strftime('%B %d, %Y')}\n**End Date:** {end_dt.strftime('%B %d, %Y')}\n**Created:** {datetime.utcnow().strftime('%B %d, %Y')}",
                inline=True
            )
            
            # Management Information
            embed.add_field(
                name="👤 Management",
                value=f"**Project Manager:** {interaction.user.mention}\n**Department:** Project Management\n**Priority:** Standard",
                inline=True
            )
            
            # Project Description
            embed.add_field(
                name="📝 Project Description",
                value=f"```\n{description[:300] + ('...' if len(description) > 300 else '')}```",
                inline=False
            )
            
            # Next Steps
            embed.add_field(
                name="🚀 Next Steps",
                value="• Use `/update_project` to change project status\n• Use `/list_projects` to view all projects\n• Monitor progress regularly\n• Update status as project advances",
                inline=False
            )
            
            embed.set_image(url=PROJECT_VISUALS['create_gif'])
            embed.set_footer(text=f"Project ID: {new_project.id} • Created on {datetime.utcnow().strftime('%B %d, %Y at %I:%M %p')}")
            
            await interaction.response.send_message(embed=embed)
            logger.info(f"Project created: {name} by {interaction.user.name}")
            
        except Exception as e:
            logger.error(f"Error creating project: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Create Project",
                description="**Something went wrong while creating the project!** 🔄\n*Please try again or contact support.*",
                color=PROJECT_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="update_project", description="Update a project's status with professional tracking (Manager/Admin only)")
    @app_commands.describe(
        project_id="ID of the project to update",
        status="New status for the project"
    )
    @app_commands.choices(status=[
        app_commands.Choice(name="🚀 Active Project", value="active"),
        app_commands.Choice(name="⏸️ On Hold", value="on_hold"),
        app_commands.Choice(name="✅ Completed", value="completed"),
        app_commands.Choice(name="❌ Cancelled", value="cancelled"),
    ])
    @app_commands.default_permissions(administrator=True)
    async def update_project(
        self, 
        interaction: discord.Interaction, 
        project_id: int, 
        status: str
    ):
        try:
            # Check authorization with enhanced error message
            if not is_authorized_user(interaction.user):
                error_embed = discord.Embed(
                    title="❌ Access Denied",
                    description="**You don't have permission to update projects!** 🚫\n*Only Managers and Administrators can update projects.*",
                    color=PROJECT_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="🔑 Required Permissions", 
                    value="• Manager Role\n• Administrator Role", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            session = get_db_session()
            project = session.query(Project).filter_by(id=project_id).first()
            
            if not project:
                error_embed = discord.Embed(
                    title="❌ Project Not Found",
                    description=f"**No project found with ID: #{project_id}**\n*Please check the project ID and try again.*",
                    color=PROJECT_VISUALS['error_color']
                )
                error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
                error_embed.add_field(
                    name="💡 Tip", 
                    value="Use `/list_projects` to view all projects with their IDs!", 
                    inline=False
                )
                await interaction.response.send_message(embed=error_embed, ephemeral=True)
                return
            
            old_status = project.status
            project.status = status
            project.updated_at = datetime.utcnow()
            session.commit()
            
            # Create beautiful update confirmation
            status_info = PROJECT_STATUS_INFO[status]
            old_status_info = PROJECT_STATUS_INFO.get(old_status, PROJECT_STATUS_INFO['active'])
            
            embed = discord.Embed(
                title="✅ Project Status Updated Successfully!",
                description=f"**{project.name}** status has been updated! 🔄\n*Professional project management system*",
                color=status_info['color']
            )
            
            embed.set_author(name=f"🔄 Updated by {interaction.user.name}", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Project Information
            embed.add_field(
                name="📋 Project Details",
                value=f"**Name:** {project.name}\n**ID:** #{project.id}\n**Duration:** {format_project_duration(project.start_date, project.end_date)}",
                inline=True
            )
            
            # Status Change Information
            embed.add_field(
                name="📊 Status Update",
                value=f"```yaml\nFrom: {old_status_info['name']}\nTo:   {status_info['name']}\nTime: {datetime.utcnow().strftime('%I:%M %p')}```",
                inline=True
            )
            
            # Timeline Information
            if project.start_date and project.end_date:
                embed.add_field(
                    name="📅 Timeline",
                    value=f"**Start:** {project.start_date.strftime('%B %d, %Y')}\n**End:** {project.end_date.strftime('%B %d, %Y')}\n**Updated:** {datetime.utcnow().strftime('%B %d, %Y')}",
                    inline=True
                )
            
            # Add description
            if project.description:
                embed.add_field(
                    name="📝 Project Description",
                    value=f"```\n{project.description[:300] + ('...' if len(project.description) > 300 else '')}```",
                    inline=False
                )
            
            # Special handling for completion
            if status == 'completed':
                embed.add_field(
                    name="🎉 Project Completed!",
                    value=f"**Congratulations!** 🏆\n• Project has been successfully completed\n• All milestones achieved\n• Great work on finishing this project!",
                    inline=False
                )
                embed.set_image(url=PROJECT_VISUALS['complete_gif'])
            else:
                embed.set_image(url=PROJECT_VISUALS['update_gif'])
            
            embed.set_footer(text=f"Project ID: {project.id} • Updated on {datetime.utcnow().strftime('%B %d, %Y at %I:%M %p')}")
            
            await interaction.response.send_message(embed=embed)
            logger.info(f"Project {project_id} status updated from {old_status} to {status} by {interaction.user.name}")
            
        except Exception as e:
            logger.error(f"Error updating project: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Update Project",
                description="**Something went wrong while updating the project!** 🔄\n*Please try again or contact support.*",
                color=PROJECT_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

    @app_commands.command(name="list_projects", description="View all projects with professional dashboard")
    @app_commands.describe(status="Filter projects by status (optional)")
    @app_commands.choices(status=[
        app_commands.Choice(name="📊 All Projects", value="all"),
        app_commands.Choice(name="🚀 Active Projects", value="active"),
        app_commands.Choice(name="⏸️ On Hold", value="on_hold"),
        app_commands.Choice(name="✅ Completed", value="completed"),
        app_commands.Choice(name="❌ Cancelled", value="cancelled"),
    ])
    async def list_projects(
        self, 
        interaction: discord.Interaction,
        status: str = "all"
    ):
        try:
            session = get_db_session()
            query = session.query(Project)
            
            if status != "all":
                query = query.filter_by(status=status)
                
            projects = query.order_by(Project.start_date.desc()).all()
            
            if not projects:
                # Create no projects message
                if status == 'all':
                    no_projects_msg = "Create your first project using `/create_project`!"
                else:
                    clean_status = status.replace("_", " ")
                    no_projects_msg = f"No {clean_status} projects found."
                
                embed = discord.Embed(
                    title="📊 Project Management Dashboard",
                    description=f"**No projects found!** 🎯\n*{no_projects_msg}*\n\nReady to start managing projects!",
                    color=PROJECT_VISUALS['info_color']
                )
                embed.set_author(name=f"👤 {interaction.user.name}'s Dashboard", icon_url=interaction.user.display_avatar.url)
                embed.set_thumbnail(url="https://media.giphy.com/media/26tn33aiTi1jkl6H6/giphy.gif")
                
                embed.add_field(
                    name="🎯 Project Management",
                    value="```yaml\nNo active projects!\nTime to start planning!```",
                    inline=False
                )
                
                embed.set_image(url=PROJECT_VISUALS['management_image'])
                embed.set_footer(text="Use /create_project to add new projects • Professional project management")
                
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return
            
            # Create main dashboard embed
            filter_text = f" ({status.replace('_', ' ').title()})" if status != 'all' else ''
            embed = discord.Embed(
                title=f"📊 Project Management Dashboard{filter_text}",
                description=f"**Project Portfolio Overview** 💼\n*Found {len(projects)} project{'s' if len(projects) != 1 else ''} • Professional tracking system*",
                color=PROJECT_VISUALS['info_color']
            )
            
            embed.set_author(name=f"👤 {interaction.user.name}'s Dashboard", icon_url=interaction.user.display_avatar.url)
            embed.set_thumbnail(url=interaction.user.display_avatar.url)
            
            # Group projects by status
            project_groups = {}
            total_duration = 0
            completed_count = 0
            
            for project in projects:
                if project.status not in project_groups:
                    project_groups[project.status] = []
                project_groups[project.status].append(project)
                
                # Calculate statistics
                if project.start_date and project.end_date:
                    total_duration += (project.end_date - project.start_date).days
                if project.status == 'completed':
                    completed_count += 1
            
            # Add summary statistics
            avg_duration = total_duration // len(projects) if projects else 0
            completion_rate = (completed_count / len(projects)) * 100 if projects else 0
            
            embed.add_field(
                name="📊 Portfolio Statistics",
                value=f"```yaml\nTotal Projects: {len(projects)}\nCompleted:      {completed_count}\nActive:         {len(project_groups.get('active', []))}\nOn Hold:        {len(project_groups.get('on_hold', []))}\nAvg Duration:   {avg_duration} days```",
                inline=True
            )
            
            # Add management insights
            management_status = "🔥 Excellent" if completion_rate >= 80 else "📈 Good" if completion_rate >= 60 else "⚡ Needs Focus"
            
            embed.add_field(
                name="🎯 Management Insights",
                value=f"```yaml\nCompletion Rate: {completion_rate:.1f}%\nStatus: {management_status}\nRank: {('Top Manager' if completion_rate >= 90 else 'Great Work' if completion_rate >= 70 else 'Keep Going')}```",
                inline=True
            )
            
            # Add fields for each status group
            for project_status, status_projects in project_groups.items():
                status_info = PROJECT_STATUS_INFO.get(project_status, PROJECT_STATUS_INFO['active'])
                project_list = ""
                
                for project in status_projects[:3]:  # Limit to 3 projects per group for readability
                    duration_info = format_project_duration(project.start_date, project.end_date)
                    project_list += f"🔹 **#{project.id}** {project.name[:25] + ('...' if len(project.name) > 25 else '')}\n📅 {duration_info}\n📝 {project.description[:50] + ('...' if len(project.description) > 50 else '')}\n\n"
                
                if len(status_projects) > 3:
                    project_list += f"*📊 ... and {len(status_projects) - 3} more projects*\n"
                
                embed.add_field(
                    name=f"{status_info['emoji']} {status_info['name']} ({len(status_projects)})",
                    value=project_list or "No projects",
                    inline=len(project_groups) <= 2
                )
            
            # Add action guidance
            active_count = len(project_groups.get('active', []))
            on_hold_count = len(project_groups.get('on_hold', []))
            
            if on_hold_count > 0:
                embed.add_field(
                    name="⚠️ Action Required",
                    value=f"You have **{on_hold_count} project{'s' if on_hold_count != 1 else ''}** on hold!\nReview them with `/update_project` to resume progress.",
                    inline=False
                )
            elif active_count > 0:
                embed.add_field(
                    name="🚀 Active Management",
                    value=f"You have **{active_count} active project{'s' if active_count != 1 else ''}**!\nKeep monitoring progress and update status as needed.",
                    inline=False
                )
            
            embed.set_image(url=PROJECT_VISUALS['management_image'])
            embed.set_footer(text="💡 Use /update_project <id> <status> to update • /create_project to add new")
            
            await interaction.response.send_message(embed=embed, ephemeral=True)

        except Exception as e:
            logger.error(f"Error listing projects: {e}")
            error_embed = discord.Embed(
                title="❌ Failed to Load Project Dashboard",
                description="**Something went wrong while loading projects!** 🔄\n*Please try again or contact support.*",
                color=PROJECT_VISUALS['error_color']
            )
            error_embed.set_thumbnail(url="https://media.giphy.com/media/14uQ3cOFteDaU/giphy.gif")
            await interaction.response.send_message(embed=error_embed, ephemeral=True)

async def setup(bot):
    await bot.add_cog(ProjectTracker(bot)) 
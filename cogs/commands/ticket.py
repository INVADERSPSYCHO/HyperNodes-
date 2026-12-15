import re
import discord
from discord.ext import commands

PANEL_COLOR = 0x3498DB

async def create_hosting_ticket(interaction, category):
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        return await interaction.response.send_message("This panel only works inside a server.", ephemeral=True)

    if not interaction.message.embeds:
        return await interaction.response.send_message("Invalid ticket panel.", ephemeral=True)

    footer = interaction.message.embeds[0].footer.text or ""
    match = re.search(r"STAFF_ROLE_ID:(\d+)", footer)
    if not match:
        return await interaction.response.send_message("Panel configuration is missing. Ask an admin to resend it.", ephemeral=True)

    staff_role = interaction.guild.get_role(int(match.group(1)))
    if staff_role is None:
        return await interaction.response.send_message("Support role not found. Ask an admin to resend the panel.", ephemeral=True)

    me = interaction.guild.me
    if not me or not me.guild_permissions.manage_channels:
        return await interaction.response.send_message("I need Manage Channels permission.", ephemeral=True)

    existing = discord.utils.find(
        lambda c: isinstance(c, discord.TextChannel)
        and c.topic
        and f"ticket_owner={interaction.user.id}" in c.topic
        and "ticket_closed=true" not in c.topic,
        interaction.guild.text_channels
    )
    if existing:
        return await interaction.response.send_message(
            f"You already have an open ticket: {existing.mention}", ephemeral=True
        )

    slug = re.sub(r"[^a-z0-9-]", "", category.lower().replace(" ", "-"))[:24] or "support"
    overwrites = {
        interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True
        ),
        staff_role: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True
        ),
        me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, read_message_history=True,
            manage_channels=True
        )
    }

    try:
        channel = await interaction.guild.create_text_channel(
            name=f"{slug}-{interaction.user.name[:12]}",
            topic=f"ticket_owner={interaction.user.id};staff_role={staff_role.id};ticket_closed=false",
            overwrites=overwrites,
            reason=f"HyperNodes ticket opened by {interaction.user}"
        )
    except discord.Forbidden:
        return await interaction.response.send_message(
            "I cannot create ticket channels. Check my Manage Channels permission.", ephemeral=True
        )
    except discord.HTTPException:
        return await interaction.response.send_message(
            "Discord could not create the ticket. Please try again.", ephemeral=True
        )

    embed = discord.Embed(
        title=f"🎫 {category}",
        description=(
            f"Welcome {interaction.user.mention}!\n\n"
            "Please describe what you need help with. Our HyperNodes team will assist you shortly.\n\n"
            f"**Support Team:** {staff_role.mention}"
        ),
        color=PANEL_COLOR
    )
    embed.set_footer(text="HyperNodes • Community First")
    await channel.send(
        content=f"{interaction.user.mention} {staff_role.mention}",
        embed=embed,
        view=TicketCloseView()
    )
    await interaction.response.send_message(
        f"Your ticket has been created: {channel.mention}", ephemeral=True
    )


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Purchase Hosting", emoji="🛒", style=discord.ButtonStyle.primary, custom_id="hn_ticket_purchase")
    async def purchase(self, interaction, button):
        await create_hosting_ticket(interaction, "Purchase Hosting")

    @discord.ui.button(label="Billing & Payments", emoji="💳", style=discord.ButtonStyle.secondary, custom_id="hn_ticket_billing")
    async def billing(self, interaction, button):
        await create_hosting_ticket(interaction, "Billing and Payments")

    @discord.ui.button(label="Technical Support", emoji="🛠️", style=discord.ButtonStyle.secondary, custom_id="hn_ticket_technical")
    async def technical(self, interaction, button):
        await create_hosting_ticket(interaction, "Technical Support")

    @discord.ui.button(label="Renew / Upgrade", emoji="🔄", style=discord.ButtonStyle.secondary, custom_id="hn_ticket_renew")
    async def renew(self, interaction, button):
        await create_hosting_ticket(interaction, "Renew or Upgrade")

    @discord.ui.button(label="General Enquiry", emoji="💬", style=discord.ButtonStyle.secondary, custom_id="hn_ticket_general")
    async def general(self, interaction, button):
        await create_hosting_ticket(interaction, "General Enquiry")


class CloseReasonModal(discord.ui.Modal, title="Close Support Ticket"):
    reason = discord.ui.TextInput(
        label="Closing Reason",
        placeholder="Enter why this ticket is being closed...",
        style=discord.TextStyle.paragraph,
        min_length=3,
        max_length=500,
        required=True
    )

    def __init__(self, owner_id):
        super().__init__(timeout=300)
        self.owner_id = owner_id

    async def on_submit(self, interaction: discord.Interaction):
        channel = interaction.channel
        guild = interaction.guild

        if not guild or not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "This is not a valid ticket channel.", ephemeral=True
            )

        topic = channel.topic or ""
        staff_match = re.search(r"staff_role=(\d+)", topic)

        if not staff_match or "ticket_owner=" not in topic:
            return await interaction.response.send_message(
                "Ticket details not found.", ephemeral=True
            )

        staff_role = guild.get_role(int(staff_match.group(1)))
        is_staff = isinstance(interaction.user, discord.Member) and (
            interaction.user.guild_permissions.manage_channels
            or (staff_role is not None and staff_role in interaction.user.roles)
        )

        if not is_staff:
            return await interaction.response.send_message(
                "Only support staff can close tickets.", ephemeral=True
            )

        if "ticket_closed=true" in topic:
            return await interaction.response.send_message(
                "This ticket is already closed.", ephemeral=True
            )

        await interaction.response.defer(ephemeral=True)

        reason_text = str(self.reason.value)
        dm_sent = False

        try:
            owner = guild.get_member(self.owner_id)
            if owner is None:
                owner = await interaction.client.fetch_user(self.owner_id)

            embed = discord.Embed(
                title="🔒 HyperNodes | Ticket Closed",
                description=(
                    "Your support ticket has been closed by our staff.\n\n"
                    f"**Server:** {guild.name}\n"
                    f"**Closed by:** {interaction.user}\n"
                    f"**Closing Reason:**\n{reason_text}\n\n"
                    "Thank you for choosing HyperNodes!"
                ),
                color=0x3498DB
            )
            embed.set_footer(text="HyperNodes • Community First")

            await owner.send(embed=embed)
            dm_sent = True

        except (discord.Forbidden, discord.HTTPException, discord.NotFound):
            dm_sent = False

        try:
            await channel.delete(
                reason=f"Closed by {interaction.user} | Reason: {reason_text}"
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                "I couldn't delete the ticket. Please check my Manage Channels permission.",
                ephemeral=True
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "Discord couldn't delete the ticket. Please try again.",
                ephemeral=True
            )

        message = (
            "✅ Ticket deleted successfully. DM sent to the ticket creator."
            if dm_sent else
            "✅ Ticket deleted successfully, but I couldn't DM the ticket creator."
        )
        await interaction.followup.send(message, ephemeral=True)


class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Close Ticket",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="hn_ticket_close"
    )
    async def close(self, interaction, button):
        if not interaction.guild or not isinstance(
            interaction.channel, discord.TextChannel
        ):
            return await interaction.response.send_message(
                "This is not a ticket channel.", ephemeral=True
            )

        topic = interaction.channel.topic or ""
        owner_match = re.search(r"ticket_owner=(\d+)", topic)
        staff_match = re.search(r"staff_role=(\d+)", topic)

        if not owner_match or not staff_match:
            return await interaction.response.send_message(
                "Ticket details not found.", ephemeral=True
            )

        staff_role = interaction.guild.get_role(int(staff_match.group(1)))
        is_staff = isinstance(interaction.user, discord.Member) and (
            interaction.user.guild_permissions.manage_channels
            or (staff_role is not None and staff_role in interaction.user.roles)
        )

        if not is_staff:
            return await interaction.response.send_message(
                "Only support staff can close tickets.", ephemeral=True
            )

        if "ticket_closed=true" in topic:
            return await interaction.response.send_message(
                "This ticket is already closed.", ephemeral=True
            )

        await interaction.response.send_modal(
            CloseReasonModal(int(owner_match.group(1)))
        )
class TicketSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(TicketPanelView())
        bot.add_view(TicketCloseView())

    @commands.command(name="ticketpanel")
    @commands.has_guild_permissions(manage_guild=True)
    @commands.guild_only()
    async def ticketpanel(self, ctx, channel: discord.TextChannel, staff_role: discord.Role):
        """Send the HyperNodes hosting purchase and support panel."""
        perms = channel.permissions_for(ctx.guild.me)
        if not perms.send_messages or not perms.embed_links:
            return await ctx.send("I need Send Messages and Embed Links in that channel.")

        if staff_role not in ctx.guild.roles:
            return await ctx.send("Please select a valid support role.")

        embed = discord.Embed(
            title="🌐 HYPERNODES | HOSTING SUPPORT",
            description=(
                "Welcome to **HyperNodes**!\n"
                "Looking to purchase hosting or need assistance with your service?\n\n"
                "Choose the button below that matches your request. "
                "A private ticket will be created and our team will help you.\n\n"
                "🛒 **Purchase Hosting** — Explore and order hosting.\n"
                "💳 **Billing & Payments** — Payment and invoice assistance.\n"
                "🛠️ **Technical Support** — Help with setup and technical issues.\n"
                "🔄 **Renew / Upgrade** — Renew or upgrade your plan.\n"
                "💬 **General Enquiry** — Other questions about HyperNodes."
            ),
            color=PANEL_COLOR
        )
        embed.set_footer(text=f"HyperNodes • Community First | STAFF_ROLE_ID:{staff_role.id}")
        await channel.send(embed=embed, view=TicketPanelView())
        await ctx.send(f"✅ HyperNodes ticket panel sent to {channel.mention}.")

    @ticketpanel.error
    async def ticketpanel_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("You need Manage Server permission to send the ticket panel.")
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send("Usage: `.ticketpanel #channel @SupportRole`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("Please mention a valid text channel and support role.")
        else:
            raise error


async def setup(bot):
    await bot.add_cog(TicketSystem(bot))

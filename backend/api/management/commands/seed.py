"""
Seed the database with realistic demo data for all three roles.

Usage:
    python manage.py seed           # create data (skips if already seeded)
    python manage.py seed --reset   # wipe existing seed data first
"""
from django.core.management.base import BaseCommand
from api.models import User, Ticket, Message


USERS = [
    # (username, email, password, name, role, is_staff, is_superuser)
    ("admin",     "admin@support.com",     "Admin@1234",     "Admin User",       "admin",    True,  True),
    ("agent1",    "agent1@support.com",    "Agent@1234",     "Alice Agent",      "agent",    False, False),
    ("agent2",    "agent2@support.com",    "Agent@1234",     "Bob Agent",        "agent",    False, False),
    ("customer1", "customer1@support.com", "Customer@1234",  "Carol Customer",   "customer", False, False),
    ("customer2", "customer2@support.com", "Customer@1234",  "Dave Customer",    "customer", False, False),
    ("customer3", "customer3@support.com", "Customer@1234",  "Eve Customer",     "customer", False, False),
]

TICKETS = [
    # (creator_username, assignee_username, title, description, category, status, priority)
    (
        "customer1", "agent1",
        "Cannot access my account",
        "I have been locked out of my account since yesterday. Password reset email is not arriving.",
        "account", "in_progress", "high",
    ),
    (
        "customer1", None,
        "Billing charge not recognised",
        "There is an unexpected charge of $49.99 on my invoice dated last month.",
        "billing", "open", "medium",
    ),
    (
        "customer2", "agent1",
        "Application crashes on startup",
        "After the latest update the desktop app crashes immediately when opened on Windows 11.",
        "bug", "in_progress", "critical",
    ),
    (
        "customer2", None,
        "Feature request: dark mode",
        "Please add a dark mode option to the web dashboard.",
        "general", "open", "low",
    ),
    (
        "customer3", "agent2",
        "Server response time degraded",
        "API response times have increased from ~200ms to over 3 seconds since Thursday.",
        "infrastructure", "waiting", "high",
    ),
    (
        "customer3", None,
        "How do I export my data?",
        "I need to export all my support tickets and messages as a CSV file.",
        "general", "open", "low",
    ),
    (
        "customer1", "agent2",
        "Two-factor authentication not working",
        "The 2FA code sent to my phone is not being accepted even when entered immediately.",
        "account", "resolved", "medium",
    ),
]

MESSAGES = [
    # (ticket_index, sender_username, content)
    (0, "customer1", "I have tried the password reset three times already."),
    (0, "agent1",    "I can see your account. I am resetting your access now — you should receive an email within 5 minutes."),
    (0, "customer1", "Got the email, thank you!"),
    (2, "customer2", "This started happening after version 3.2.1 was installed."),
    (2, "agent1",    "Confirmed on our end. Rolling back the update — fix will deploy in 2 hours."),
    (4, "customer3", "CPU usage is also at 100% on the server."),
    (4, "agent2",    "We are investigating — holding for your confirmation on whether the issue persists after a cache clear."),
    (6, "customer1", "Still getting invalid code errors."),
    (6, "agent2",    "Resynchronised your 2FA token from our side. Please try again."),
    (6, "customer1", "Works now, thank you!"),
]


class Command(BaseCommand):
    help = "Seed the database with demo users, tickets, and messages."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing seed data before seeding.")

    def handle(self, *args, **options):
        if options["reset"]:
            usernames = [u[0] for u in USERS]
            deleted, _ = User.objects.filter(username__in=usernames).delete()
            self.stdout.write(self.style.WARNING(f"Deleted {deleted} existing seed records."))

        # ── Users ──────────────────────────────────────────────────────────────
        created_users = {}
        for username, email, password, name, role, is_staff, is_superuser in USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults=dict(
                    email=email,
                    name=name,
                    role=role,
                    is_staff=is_staff,
                    is_superuser=is_superuser,
                ),
            )
            if created:
                user.set_password(password)
                user.save()
                self.stdout.write(self.style.SUCCESS(f"  Created user: {username} ({role})"))
            else:
                self.stdout.write(f"  Skipped (exists): {username}")
            created_users[username] = user

        # ── Tickets ────────────────────────────────────────────────────────────
        ticket_objects = []
        for creator_u, assignee_u, title, desc, category, status, priority in TICKETS:
            creator = created_users[creator_u]
            assignee = created_users.get(assignee_u) if assignee_u else None
            ticket, created = Ticket.objects.get_or_create(
                title=title,
                creator=creator,
                defaults=dict(
                    description=desc,
                    category=category,
                    status=status,
                    priority=priority,
                    assignee=assignee,
                    is_critical=(priority == "critical"),
                ),
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f"  Created ticket: [{priority.upper()}] {title[:50]}"))
            ticket_objects.append(ticket)

        # ── Messages ───────────────────────────────────────────────────────────
        for ticket_idx, sender_u, content in MESSAGES:
            ticket = ticket_objects[ticket_idx]
            sender = created_users[sender_u]
            msg, created = Message.objects.get_or_create(
                ticket=ticket,
                sender=sender,
                content=content,
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f"  Created message by {sender_u} on ticket #{ticket.id}"))

        self.stdout.write(self.style.SUCCESS("\nSeed complete."))
        self.stdout.write("\nLogin credentials:")
        self.stdout.write("  admin     / Admin@1234    (admin)")
        self.stdout.write("  agent1    / Agent@1234    (agent)")
        self.stdout.write("  agent2    / Agent@1234    (agent)")
        self.stdout.write("  customer1 / Customer@1234 (customer)")
        self.stdout.write("  customer2 / Customer@1234 (customer)")
        self.stdout.write("  customer3 / Customer@1234 (customer)")

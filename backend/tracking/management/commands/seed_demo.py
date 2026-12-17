import os
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from tracking.models import Asset, Permission, Profile, Reader, Role, Zone

PERMISSIONS = {
    "dashboard.view": "View dashboard and reader health",
    "asset.view": "View assets and movement history",
    "asset.create": "Create assets",
    "asset.edit": "Edit assets",
    "asset.deactivate": "Deactivate or delete assets",
    "asset.import": "Bulk import assets from CSV",
    "asset.move": "Manually check assets in or out",
    "alert.acknowledge": "Acknowledge unseen asset alerts",
    "infrastructure.manage": "Manage readers and zones",
    "report.download": "Download movement reports",
    "user.manage": "Manage users and assign roles",
    "role.manage": "Create and edit roles and permissions",
    "audit.view": "View the audit log",
}
ROLE_SPECS = [
    ("Super Admin", "all", list(PERMISSIONS)),
    ("Plant Admin", "all", [p for p in PERMISSIONS if p != "role.manage"]),
    (
        "Zone Manager",
        "zones",
        [
            "dashboard.view",
            "asset.view",
            "asset.create",
            "asset.edit",
            "asset.move",
            "alert.acknowledge",
            "report.download",
        ],
    ),
    (
        "Operator",
        "zones",
        ["dashboard.view", "asset.view", "asset.move", "alert.acknowledge"],
    ),
    ("Viewer", "all", ["dashboard.view", "asset.view", "report.download"]),
]


class Command(BaseCommand):
    help = "Seed five roles, users, three zones/readers, and 50 demo assets; preserves existing records."

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.getenv("DEMO_PASSWORD")
        if not password:
            raise CommandError("Set DEMO_PASSWORD before seeding.")
        from django.contrib.auth.password_validation import validate_password

        validate_password(password)
        for code, desc in PERMISSIONS.items():
            Permission.objects.get_or_create(code=code, defaults={"description": desc})
        roles = []
        for name, scope, perms in ROLE_SPECS:
            role, created = Role.objects.get_or_create(
                name=name, defaults={"scope": scope, "protected": name == "Super Admin"}
            )
            if created:
                role.permissions.set(Permission.objects.filter(code__in=perms))
            roles.append(role)
        # Databases seeded before the rename (Shop Floor / RDR-SHOP) keep their assets and history.
        if not Zone.objects.filter(name="Assembly").exists():
            Zone.objects.filter(name="Shop Floor").update(name="Assembly")
        if not Reader.objects.filter(reader_id="RDR-ASSEMBLY").exists():
            Reader.objects.filter(reader_id="RDR-SHOP").update(reader_id="RDR-ASSEMBLY")
        zones = [Zone.objects.get_or_create(name=n)[0] for n in ["Stores", "Assembly", "Dispatch"]]
        for rid, zone in zip(["RDR-STORES", "RDR-ASSEMBLY", "RDR-DISPATCH"], zones):
            Reader.objects.get_or_create(reader_id=rid, defaults={"zone": zone})
        for i, (username, role) in enumerate(
            zip(["superadmin", "plantadmin", "manager", "operator", "viewer"], roles)
        ):
            user, created = User.objects.get_or_create(
                username=username, defaults={"first_name": role.name}
            )
            if created:
                user.set_password(password)
                user.save()
                p = Profile.objects.create(user=user, role=role)
                p.zones.set(
                    [zones[0]]
                    if username == "manager"
                    else [zones[1]]
                    if username == "operator"
                    else zones
                )
            elif os.getenv("RESET_DEMO_PASSWORDS", "").lower() == "true":
                # Rotation: re-apply DEMO_PASSWORD to the seeded accounts and clear any lock.
                user.set_password(password)
                user.save()
                Profile.objects.filter(user=user).update(
                    failed_logins=0, locked_at=None, must_reset_password=False
                )
                self.stdout.write(f"Reset password for {username}")
        names = [
            ("Torque wrench", "Tools"),
            ("Digital caliper", "Gauges"),
            ("ThinkPad laptop", "Laptops"),
            ("Cordless drill", "Tools"),
            ("Pressure gauge", "Gauges"),
            ("Surface laptop", "Laptops"),
            ("Socket set", "Tools"),
            ("Micrometer", "Gauges"),
            ("Angle grinder", "Tools"),
            ("Inspection tablet", "Laptops"),
        ]
        for i in range(50):
            name, category = names[i % len(names)]
            Asset.objects.get_or_create(
                tag_id=f"TAG-{i + 1:04d}",
                defaults={
                    "name": f"{name} {i // 10 + 1:02d}",
                    "category": category,
                    "assigned_to": [
                        "Aarav Patel",
                        "Maya Singh",
                        "Rohan Das",
                        "Unassigned",
                    ][i % 4],
                    "current_zone": zones[i % 3],
                    "last_seen": timezone.now() - timedelta(minutes=15 if i >= 47 else 1),
                },
            )
        self.stdout.write(
            self.style.SUCCESS(
                "Demo ready: superadmin, plantadmin, manager (Stores), operator (Assembly), viewer. Password: your DEMO_PASSWORD."
            )
        )

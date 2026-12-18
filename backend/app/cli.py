
import click

from .extensions import db
from .models import User
from .security import hash_password, validate_password_strength


def register_cli(app):
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt="Full name")
    @click.password_option()
    def create_admin(email, name, password):
        """Create an administrator account (admins cannot self-register)."""
        if (msg := validate_password_strength(password)):
            raise click.ClickException(msg)
        email = email.strip().lower()
        if User.query.filter_by(email=email).first():
            raise click.ClickException("A user with this email already exists.")
        db.session.add(User(email=email, full_name=name, password_hash=hash_password(password),
                            role="admin", phone=None))
        db.session.commit()
        click.echo(f"Admin {email} created.")

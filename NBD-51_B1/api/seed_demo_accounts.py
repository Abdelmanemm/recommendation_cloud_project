"""Create two demo accounts on a development database and print new credentials once."""

from secrets import token_urlsafe

from api import accounts
from api.auth import passwords


def main():
    for email, age_group, gender, city in (
        ("demo1@example.com", "18-24", "female", "Cairo"),
        ("demo2@example.com", "25-34", "male", "Alexandria"),
    ):
        password = token_urlsafe(18)
        try:
            user_id = accounts.create_account(email, passwords.hash(password), age_group, gender, city)
        except accounts.DuplicateEmail:
            print(f"{email} already exists. Its password is unchanged.")
        else:
            print(f"User {user_id}: {email} / {password}")


if __name__ == "__main__":
    main()

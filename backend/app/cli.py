"""Interactive administration commands."""

import sys
import warnings
from getpass import GetPassWarning, getpass

from argon2.exceptions import HashingError
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_session_factory
from app.core.security import PasswordPolicyError
from app.services.admin import BootstrapError, create_first_admin, normalize_email


def main() -> int:
    if sys.argv[1:] == ["seed-demo"]:
        from app.services.demo import seed

        try:
            seed()
        except (ValueError, SQLAlchemyError, HashingError):
            print(
                "Проверьте изолированную demo-БД, миграции и DEMO_PASSWORD.",
                file=sys.stderr,
            )
            return 1
        print("Демонстрационные данные готовы.")
        return 0
    if sys.argv[1:] != ["create-admin"]:
        print(
            "Использование: python -m app.cli create-admin | seed-demo", file=sys.stderr
        )
        return 2
    try:
        email = normalize_email(input("Email: "))
        first_name = input("Имя: ")
        last_name = input("Фамилия: ")
        if input(f"Вы проверили адрес {email}? Введите «да»: ").strip().lower() != "да":
            raise BootstrapError("Адрес не подтверждён.")
        # Never let getpass fall back to echoed input.
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Пароль (15–128 символов): ")
            if password != getpass("Повторите пароль: "):
                raise BootstrapError("Пароли не совпадают.")
        create_first_admin(
            get_session_factory(),
            email=email,
            first_name=first_name,
            last_name=last_name,
            password=password,
            email_confirmed=True,
        )
    except (BootstrapError, PasswordPolicyError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError, GetPassWarning):
        print("Ввод прерван или скрытый ввод недоступен.", file=sys.stderr)
        return 1
    except (SQLAlchemyError, OSError, HashingError):
        print(
            "Ошибка создания администратора. Проверьте конфигурацию и состояние БД.",
            file=sys.stderr,
        )
        return 1
    print("Первый администратор создан.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

import os
import time
from pathlib import Path

import psycopg2
from psycopg2 import OperationalError


DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "forum_logs")
DB_USER = os.getenv("DB_USER", "forum_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "forum_password")

DATASET_DIR = Path("dataset")


def get_connection(max_attempts: int = 20, delay_seconds: int = 3):
    for attempt in range(1, max_attempts + 1):
        try:
            return psycopg2.connect(
                host=DB_HOST,
                port=DB_PORT,
                dbname=DB_NAME,
                user=DB_USER,
                password=DB_PASSWORD,
            )
        except OperationalError as exc:
            if attempt == max_attempts:
                raise exc
            print(f"Ожидание готовности БД: попытка {attempt}/{max_attempts}")
            time.sleep(delay_seconds)


def require_file(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(
            f"Файл не найден: {path}. Сначала запусти scripts/generate_data.py"
        )


def copy_csv(cursor, table_name: str, columns: list[str], file_path: Path) -> None:
    require_file(file_path)
    with file_path.open("r", encoding="utf-8") as file:
        cursor.copy_expert(
            f"""
            COPY {table_name} ({", ".join(columns)})
            FROM STDIN
            WITH (FORMAT CSV, HEADER TRUE, NULL '')
            """,
            file,
        )


def main() -> None:
    conn = get_connection()
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            cur.execute("""
                TRUNCATE TABLE
                    forum_event_log,
                    forum_message,
                    forum_topic,
                    forum_session,
                    visitor,
                    forum_user
                RESTART IDENTITY CASCADE;
            """)

            copy_csv(
                cur,
                "forum_user",
                ["id", "username", "email", "registered_at"],
                DATASET_DIR / "forum_user.csv",
            )

            copy_csv(
                cur,
                "visitor",
                ["id", "visitor_token", "first_seen_at"],
                DATASET_DIR / "visitor.csv",
            )

            copy_csv(
                cur,
                "forum_session",
                ["id", "user_id", "visitor_id", "login_at", "logout_at"],
                DATASET_DIR / "forum_session.csv",
            )

            copy_csv(
                cur,
                "forum_topic",
                ["id", "created_by_user_id", "created_in_session_id", "title", "created_at", "deleted_at"],
                DATASET_DIR / "forum_topic.csv",
            )

            copy_csv(
                cur,
                "forum_message",
                ["id", "topic_id", "user_id", "visitor_id", "session_id", "message_text", "created_at"],
                DATASET_DIR / "forum_message.csv",
            )

            cur.execute("""
                DROP TABLE IF EXISTS staging_forum_event_log;
                CREATE TEMP TABLE staging_forum_event_log (
                    event_time      TIMESTAMP,
                    user_id         BIGINT,
                    visitor_id      BIGINT,
                    session_id      BIGINT,
                    action_code     VARCHAR(50),
                    entity_type     VARCHAR(50),
                    entity_id       BIGINT,
                    description     TEXT,
                    is_success      BOOLEAN,
                    error_message   TEXT
                );
            """)

            copy_csv(
                cur,
                "staging_forum_event_log",
                [
                    "event_time",
                    "user_id",
                    "visitor_id",
                    "session_id",
                    "action_code",
                    "entity_type",
                    "entity_id",
                    "description",
                    "is_success",
                    "error_message",
                ],
                DATASET_DIR / "forum_event_log.csv",
            )

            cur.execute("""
                INSERT INTO forum_event_log (
                    event_time,
                    user_id,
                    visitor_id,
                    session_id,
                    action_type_id,
                    entity_type,
                    entity_id,
                    description,
                    is_success,
                    error_message
                )
                SELECT
                    s.event_time,
                    s.user_id,
                    s.visitor_id,
                    s.session_id,
                    lat.id,
                    s.entity_type,
                    s.entity_id,
                    s.description,
                    s.is_success,
                    s.error_message
                FROM staging_forum_event_log s
                JOIN log_action_type lat
                    ON lat.code = s.action_code
                ORDER BY s.event_time, s.action_code, s.entity_id NULLS LAST;
            """)

        conn.commit()
        print("Данные успешно загружены в postgresql")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()

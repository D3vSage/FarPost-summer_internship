import argparse
import calendar
import csv
import os
import random
from datetime import datetime, timedelta
from typing import Any


DATASET_DIR = "dataset"
MIN_ACTIONS_PER_DAY = 5


def ensure_dataset_dir() -> None:
    os.makedirs(DATASET_DIR, exist_ok=True)


def write_csv(path: str, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def days_of_month(year: int, month: int) -> list[datetime]:
    days_in_month = calendar.monthrange(year, month)[1]
    start = datetime(year, month, 1)
    return [start + timedelta(days=i) for i in range(days_in_month)]


def random_time_in_window(day: datetime, start_hour: int, end_hour: int) -> datetime:
    start_dt = day.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    end_dt = day.replace(hour=end_hour, minute=59, second=59, microsecond=0)
    delta_seconds = int((end_dt - start_dt).total_seconds())
    return start_dt + timedelta(seconds=random.randint(0, delta_seconds))


def choose_free_visitor(visitors: list[dict[str, Any]], busy_visitor_ids: set[int]) -> dict[str, Any]:
    free_visitors = [visitor for visitor in visitors if visitor["id"] not in busy_visitor_ids]
    if not free_visitors:
        raise RuntimeError("Недостаточно свободных посетителей для анонимного действия")
    return random.choice(free_visitors)


def active_topics(topics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [topic for topic in topics if topic["deleted_at"] == ""]


def generate_data(year: int, month: int, seed: int | None = None) -> None:
    if seed is not None:
        random.seed(seed)

    ensure_dataset_dir()

    users: list[dict[str, Any]] = []
    visitors: list[dict[str, Any]] = []
    sessions: list[dict[str, Any]] = []
    topics: list[dict[str, Any]] = []
    messages: list[dict[str, Any]] = []
    event_logs: list[dict[str, Any]] = []

    user_id_seq = 1
    visitor_id_seq = 1
    session_id_seq = 1
    topic_id_seq = 1
    message_id_seq = 1

    for day in days_of_month(year, month):
        # счетчики на день
        login_count = random.randint(MIN_ACTIONS_PER_DAY, MIN_ACTIONS_PER_DAY + 5)
        first_visit_count = random.randint(login_count + 3, login_count + 10)
        registration_count = random.randint(MIN_ACTIONS_PER_DAY, MIN_ACTIONS_PER_DAY + 3)
        create_topic_success_count = random.randint(MIN_ACTIONS_PER_DAY + 2, MIN_ACTIONS_PER_DAY + 6)
        create_topic_fail_count = random.randint(2, 4)
        view_topic_count = random.randint(MIN_ACTIONS_PER_DAY, MIN_ACTIONS_PER_DAY + 5)
        create_message_total = random.randint(MIN_ACTIONS_PER_DAY + 1, MIN_ACTIONS_PER_DAY + 7)
        delete_topic_count = random.randint(MIN_ACTIONS_PER_DAY, create_topic_success_count - 1)

        authenticated_view_count = view_topic_count // 2
        anonymous_view_count = view_topic_count - authenticated_view_count
        anonymous_message_count = create_message_total // 2
        authenticated_message_count = create_message_total - anonymous_message_count

        # первый заход на сайт
        day_visitors: list[dict[str, Any]] = []
        for _ in range(first_visit_count):
            event_time = random_time_in_window(day, 0, 5)
            visitor = {
                "id": visitor_id_seq,
                "visitor_token": f"visitor_token_{visitor_id_seq}",
                "first_seen_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            visitors.append(visitor)
            day_visitors.append(visitor)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": "",
                "visitor_id": visitor["id"],
                "session_id": "",
                "action_code": "first_visit",
                "entity_type": "visitor",
                "entity_id": visitor["id"],
                "description": "Первый заход посетителя на сайт",
                "is_success": "true",
                "error_message": "",
            })
            visitor_id_seq += 1

        # регистрация
        registration_visitors = random.sample(day_visitors, k=registration_count)
        for visitor in registration_visitors:
            event_time = random_time_in_window(day, 6, 8)
            user = {
                "id": user_id_seq,
                "username": f"user_{user_id_seq}",
                "email": f"user_{user_id_seq}@example.com",
                "registered_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            users.append(user)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": user["id"],
                "visitor_id": visitor["id"],
                "session_id": "",
                "action_code": "registration",
                "entity_type": "user",
                "entity_id": user["id"],
                "description": "Посетитель зарегистрировал новый аккаунт",
                "is_success": "true",
                "error_message": "",
            })
            user_id_seq += 1

        # логин и открытие сессийй
        day_sessions: list[dict[str, Any]] = []
        busy_visitor_ids: set[int] = set()
        for _ in range(login_count):
            event_time = random_time_in_window(day, 9, 10)
            visitor = choose_free_visitor(visitors, busy_visitor_ids)
            user = random.choice(users)

            session = {
                "id": session_id_seq,
                "user_id": user["id"],
                "visitor_id": visitor["id"],
                "login_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "logout_at": "",
            }
            sessions.append(session)
            day_sessions.append(session)
            busy_visitor_ids.add(visitor["id"])

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": user["id"],
                "visitor_id": visitor["id"],
                "session_id": session["id"],
                "action_code": "login",
                "entity_type": "session",
                "entity_id": session["id"],
                "description": "Пользователь вошёл в систему",
                "is_success": "true",
                "error_message": "",
            })
            session_id_seq += 1

        # неуспешное создание темы без логина
        for _ in range(create_topic_fail_count):
            event_time = random_time_in_window(day, 11, 11)
            visitor = choose_free_visitor(visitors, busy_visitor_ids)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": "",
                "visitor_id": visitor["id"],
                "session_id": "",
                "action_code": "create_topic",
                "entity_type": "topic",
                "entity_id": "",
                "description": "Неуспешная попытка создания темы без авторизации",
                "is_success": "false",
                "error_message": "Topic creation failed: user is not logged in",
            })

        # успешное создание тем только из активных сессий
        for _ in range(create_topic_success_count):
            event_time = random_time_in_window(day, 12, 13)
            session = random.choice(day_sessions)
            topic = {
                "id": topic_id_seq,
                "created_by_user_id": session["user_id"],
                "created_in_session_id": session["id"],
                "title": f"Тема {topic_id_seq}",
                "created_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "deleted_at": "",
            }
            topics.append(topic)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "action_code": "create_topic",
                "entity_type": "topic",
                "entity_id": topic["id"],
                "description": "Авторизованный пользователь создал тему",
                "is_success": "true",
                "error_message": "",
            })
            topic_id_seq += 1

        # просмотр тем
        current_topics = active_topics(topics)
        for _ in range(anonymous_view_count):
            event_time = random_time_in_window(day, 14, 15)
            visitor = choose_free_visitor(visitors, busy_visitor_ids)
            topic = random.choice(current_topics)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": "",
                "visitor_id": visitor["id"],
                "session_id": "",
                "action_code": "view_topic",
                "entity_type": "topic",
                "entity_id": topic["id"],
                "description": "Анонимный посетитель открыл тему",
                "is_success": "true",
                "error_message": "",
            })

        for _ in range(authenticated_view_count):
            event_time = random_time_in_window(day, 14, 15)
            session = random.choice(day_sessions)
            topic = random.choice(current_topics)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "action_code": "view_topic",
                "entity_type": "topic",
                "entity_id": topic["id"],
                "description": "Авторизованный пользователь открыл тему",
                "is_success": "true",
                "error_message": "",
            })

        # написание сообщений
        current_topics = active_topics(topics)
        for _ in range(anonymous_message_count):
            event_time = random_time_in_window(day, 16, 17)
            visitor = choose_free_visitor(visitors, busy_visitor_ids)
            topic = random.choice(current_topics)

            message = {
                "id": message_id_seq,
                "topic_id": topic["id"],
                "user_id": "",
                "visitor_id": visitor["id"],
                "session_id": "",
                "message_text": f"Анонимное сообщение {message_id_seq}",
                "created_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            messages.append(message)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": "",
                "visitor_id": visitor["id"],
                "session_id": "",
                "action_code": "create_message",
                "entity_type": "message",
                "entity_id": message["id"],
                "description": "Анонимный посетитель написал сообщение",
                "is_success": "true",
                "error_message": "",
            })
            message_id_seq += 1

        for _ in range(authenticated_message_count):
            event_time = random_time_in_window(day, 16, 17)
            session = random.choice(day_sessions)
            topic = random.choice(current_topics)

            message = {
                "id": message_id_seq,
                "topic_id": topic["id"],
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "message_text": f"Сообщение пользователя {message_id_seq}",
                "created_at": event_time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            messages.append(message)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "action_code": "create_message",
                "entity_type": "message",
                "entity_id": message["id"],
                "description": "Авторизованный пользователь написал сообщение",
                "is_success": "true",
                "error_message": "",
            })
            message_id_seq += 1

        # удаление тем
        current_topics = active_topics(topics)
        for _ in range(delete_topic_count):
            event_time = random_time_in_window(day, 18, 19)
            session = random.choice(day_sessions)
            topic = random.choice(current_topics)
            topic["deleted_at"] = event_time.strftime("%Y-%m-%d %H:%M:%S")
            current_topics = active_topics(topics)

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "action_code": "delete_topic",
                "entity_type": "topic",
                "entity_id": topic["id"],
                "description": "Авторизованный пользователь удалил тему",
                "is_success": "true",
                "error_message": "",
            })

        # логаут
        logout_sessions = random.sample(day_sessions, k=len(day_sessions))
        for session in logout_sessions:
            event_time = random_time_in_window(day, 20, 22)
            session["logout_at"] = event_time.strftime("%Y-%m-%d %H:%M:%S")

            event_logs.append({
                "event_time": event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "user_id": session["user_id"],
                "visitor_id": session["visitor_id"],
                "session_id": session["id"],
                "action_code": "logout",
                "entity_type": "session",
                "entity_id": session["id"],
                "description": "Пользователь вышел из системы",
                "is_success": "true",
                "error_message": "",
            })

    users.sort(key=lambda row: row["id"])
    visitors.sort(key=lambda row: row["id"])
    sessions.sort(key=lambda row: row["id"])
    topics.sort(key=lambda row: row["id"])
    messages.sort(key=lambda row: row["id"])
    event_logs.sort(key=lambda row: (row["event_time"], row["action_code"], str(row["entity_id"])))

    write_csv(
        os.path.join(DATASET_DIR, "forum_user.csv"),
        ["id", "username", "email", "registered_at"],
        users,
    )

    write_csv(
        os.path.join(DATASET_DIR, "visitor.csv"),
        ["id", "visitor_token", "first_seen_at"],
        visitors,
    )

    write_csv(
        os.path.join(DATASET_DIR, "forum_session.csv"),
        ["id", "user_id", "visitor_id", "login_at", "logout_at"],
        sessions,
    )

    write_csv(
        os.path.join(DATASET_DIR, "forum_topic.csv"),
        ["id", "created_by_user_id", "created_in_session_id", "title", "created_at", "deleted_at"],
        topics,
    )

    write_csv(
        os.path.join(DATASET_DIR, "forum_message.csv"),
        ["id", "topic_id", "user_id", "visitor_id", "session_id", "message_text", "created_at"],
        messages,
    )

    write_csv(
        os.path.join(DATASET_DIR, "forum_event_log.csv"),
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
        event_logs,
    )

    print(f"Датасет успешно сгенерирован за {year}-{month:02d}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Генерация логов форума за указанный месяц")
    parser.add_argument("--year", type=int, required=True, help="Год генерации, например 2026")
    parser.add_argument("--month", type=int, required=True, help="Месяц генерации, например 1")
    parser.add_argument("--seed", type=int, required=False, help="Необязательный seed для воспроизводимости")
    args = parser.parse_args()

    if args.month < 1 or args.month > 12:
        raise ValueError("Месяц должен быть в диапазоне от 1 до 12")

    generate_data(args.year, args.month, args.seed)


if __name__ == "__main__":
    main()

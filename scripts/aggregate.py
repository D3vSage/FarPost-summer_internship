import argparse
import csv
import os
import re
import time
from datetime import timedelta
from pathlib import Path

import psycopg2
from dateutil import parser as dt_parser
from psycopg2 import OperationalError


DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "forum_logs")
DB_USER = os.getenv("DB_USER", "forum_user")
DB_PASSWORD = os.getenv("DB_PASSWORD", "forum_password")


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


def parse_period(period_str: str):
    date_pattern = re.compile(
        r"\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[./-]\d{2}[./-]\d{4}|\d{8})\b"
    )
    raw_dates = date_pattern.findall(period_str)

    if len(raw_dates) != 2:
        raise ValueError(
            "Не удалось распознать период. Передай строку, содержащую ровно две даты."
        )

    start_date = dt_parser.parse(raw_dates[0], dayfirst=True).date()
    end_date = dt_parser.parse(raw_dates[1], dayfirst=True).date()

    if end_date < start_date:
        raise ValueError("Дата окончания периода не может быть раньше даты начала")

    return start_date, end_date


def main() -> None:
    parser = argparse.ArgumentParser(description="Агрегация логов форума в CSV")
    parser.add_argument("--period", required=True, help="Строка с двумя датами периода")
    parser.add_argument("--output", required=True, help="Путь к итоговому CSV")
    args = parser.parse_args()

    start_date, end_date = parse_period(args.period)
    series_start = start_date - timedelta(days=1)

    conn = get_connection()

    try:
        with conn.cursor() as cur:
            cur.execute("""
                WITH params AS (
                    SELECT
                        %s::date AS start_date,
                        %s::date AS end_date,
                        %s::date AS series_start
                ),
                series_days AS (
                    SELECT generate_series(
                        (SELECT series_start FROM params),
                        (SELECT end_date FROM params),
                        interval '1 day'
                    )::date AS day
                ),
                action_dates AS (
                    SELECT
                        DATE(fel.event_time) AS day,
                        lat.code AS action_code,
                        fel.is_success,
                        fel.user_id
                    FROM forum_event_log fel
                    JOIN log_action_type lat
                        ON lat.id = fel.action_type_id
                    JOIN params p
                        ON DATE(fel.event_time) <= p.end_date
                ),
                registrations AS (
                    SELECT
                        day,
                        COUNT(*) AS new_accounts
                    FROM action_dates
                    WHERE action_code = 'registration'
                      AND is_success = TRUE
                    GROUP BY day
                ),
                messages AS (
                    SELECT
                        day,
                        COUNT(*) FILTER (WHERE is_success = TRUE) AS total_messages,
                        COUNT(*) FILTER (
                            WHERE is_success = TRUE
                              AND user_id IS NULL
                        ) AS anonymous_messages
                    FROM action_dates
                    WHERE action_code = 'create_message'
                    GROUP BY day
                ),
                topic_changes AS (
                    SELECT
                        day,
                        COUNT(*) FILTER (
                            WHERE action_code = 'create_topic'
                              AND is_success = TRUE
                        ) AS created_topics,
                        COUNT(*) FILTER (
                            WHERE action_code = 'delete_topic'
                              AND is_success = TRUE
                        ) AS deleted_topics
                    FROM action_dates
                    WHERE action_code IN ('create_topic', 'delete_topic')
                    GROUP BY day
                ),
                topic_changes_by_day AS (
                    SELECT
                        sd.day,
                        COALESCE(tc.created_topics, 0) AS created_topics,
                        COALESCE(tc.deleted_topics, 0) AS deleted_topics,
                        COALESCE(tc.created_topics, 0) - COALESCE(tc.deleted_topics, 0) AS net_topics_change
                    FROM series_days sd
                    LEFT JOIN topic_changes tc
                        ON tc.day = sd.day
                ),
                initial_topics AS (
                    SELECT
                        COALESCE(SUM(
                            CASE
                                WHEN lat.code = 'create_topic' AND fel.is_success = TRUE THEN 1
                                WHEN lat.code = 'delete_topic' AND fel.is_success = TRUE THEN -1
                                ELSE 0
                            END
                        ), 0) AS topics_before_series
                    FROM forum_event_log fel
                    JOIN log_action_type lat
                        ON lat.id = fel.action_type_id
                    JOIN params p
                        ON DATE(fel.event_time) < p.series_start
                    WHERE lat.code IN ('create_topic', 'delete_topic')
                ),
                topic_totals AS (
                    SELECT
                        t.day,
                        t.created_topics,
                        t.deleted_topics,
                        (SELECT topics_before_series FROM initial_topics)
                        + SUM(t.net_topics_change) OVER (
                            ORDER BY t.day
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                        ) AS topics_total_end_of_day
                    FROM topic_changes_by_day t
                ),
                final_rows AS (
                    SELECT
                        tt.day,
                        tt.created_topics,
                        tt.topics_total_end_of_day,
                        LAG(tt.topics_total_end_of_day) OVER (ORDER BY tt.day) AS prev_topics_total
                    FROM topic_totals tt
                )
                SELECT
                    fr.day,
                    COALESCE(r.new_accounts, 0) AS new_accounts,
                    CASE
                        WHEN COALESCE(m.total_messages, 0) = 0 THEN 0
                        ELSE ROUND(100.0 * m.anonymous_messages / m.total_messages, 2)
                    END AS anonymous_messages_pct,
                    COALESCE(m.total_messages, 0) AS total_messages,
                    CASE
                        WHEN fr.day < (SELECT start_date FROM params) THEN NULL
                        WHEN fr.prev_topics_total IS NULL OR fr.prev_topics_total = 0 THEN NULL
                        ELSE ROUND(100.0 * fr.created_topics / fr.prev_topics_total, 2)
                    END AS topic_growth_pct
                FROM final_rows fr
                LEFT JOIN registrations r
                    ON r.day = fr.day
                LEFT JOIN messages m
                    ON m.day = fr.day
                WHERE fr.day BETWEEN (SELECT start_date FROM params) AND (SELECT end_date FROM params)
                ORDER BY fr.day;
            """, (start_date, end_date, series_start))

            rows = cur.fetchall()

        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with output_path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow([
                "day",
                "new_accounts",
                "anonymous_messages_pct",
                "total_messages",
                "topic_growth_pct",
            ])
            writer.writerows(rows)

        print(f"CSV сохранён: {output_path}")

    finally:
        conn.close()


if __name__ == "__main__":
    main()

INSERT INTO log_action_type (code, name) VALUES
    ('first_visit', 'Первый заход на сайт'),
    ('registration', 'Регистрация'),
    ('login', 'Логин'),
    ('logout', 'Логаут'),
    ('create_topic', 'Создание темы'),
    ('view_topic', 'Заход в тему'),
    ('delete_topic', 'Удаление темы'),
    ('create_message', 'Написание сообщения')
ON CONFLICT (code) DO NOTHING;

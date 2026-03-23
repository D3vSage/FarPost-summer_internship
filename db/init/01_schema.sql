DROP TABLE IF EXISTS forum_event_log CASCADE;
DROP TABLE IF EXISTS forum_message CASCADE;
DROP TABLE IF EXISTS forum_topic CASCADE;
DROP TABLE IF EXISTS forum_session CASCADE;
DROP TABLE IF EXISTS visitor CASCADE;
DROP TABLE IF EXISTS forum_user CASCADE;
DROP TABLE IF EXISTS log_action_type CASCADE;

CREATE TABLE forum_user (
    id              BIGINT PRIMARY KEY,
    username        VARCHAR(100) NOT NULL UNIQUE,
    email           VARCHAR(255) NOT NULL UNIQUE,
    registered_at   TIMESTAMP NOT NULL
);

CREATE TABLE visitor (
    id              BIGINT PRIMARY KEY,
    visitor_token   VARCHAR(100) NOT NULL UNIQUE,
    first_seen_at   TIMESTAMP NOT NULL
);

CREATE TABLE forum_session (
    id              BIGINT PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES forum_user(id),
    visitor_id      BIGINT NOT NULL REFERENCES visitor(id),
    login_at        TIMESTAMP NOT NULL,
    logout_at       TIMESTAMP NULL,
    CONSTRAINT chk_session_time
        CHECK (logout_at IS NULL OR logout_at >= login_at),
    CONSTRAINT uq_session_id_user
        UNIQUE (id, user_id),
    CONSTRAINT uq_session_id_user_visitor
        UNIQUE (id, user_id, visitor_id)
);

CREATE TABLE forum_topic (
    id                      BIGINT PRIMARY KEY,
    created_by_user_id      BIGINT NOT NULL REFERENCES forum_user(id),
    created_in_session_id   BIGINT NOT NULL,
    title                   VARCHAR(255) NOT NULL,
    created_at              TIMESTAMP NOT NULL,
    deleted_at              TIMESTAMP NULL,
    CONSTRAINT fk_topic_session_user
        FOREIGN KEY (created_in_session_id, created_by_user_id)
        REFERENCES forum_session(id, user_id),
    CONSTRAINT chk_topic_time
        CHECK (deleted_at IS NULL OR deleted_at >= created_at)
);

CREATE TABLE forum_message (
    id              BIGINT PRIMARY KEY,
    topic_id        BIGINT NOT NULL REFERENCES forum_topic(id),
    user_id         BIGINT NULL REFERENCES forum_user(id),
    visitor_id      BIGINT NOT NULL REFERENCES visitor(id),
    session_id      BIGINT NULL,
    message_text    TEXT NOT NULL,
    created_at      TIMESTAMP NOT NULL,
    CONSTRAINT fk_message_session_identity
        FOREIGN KEY (session_id, user_id, visitor_id)
        REFERENCES forum_session(id, user_id, visitor_id),
    CONSTRAINT chk_message_author
        CHECK (
            (user_id IS NULL AND session_id IS NULL)
            OR
            (user_id IS NOT NULL AND session_id IS NOT NULL)
        ),
    CONSTRAINT chk_message_text
        CHECK (length(trim(message_text)) > 0)
);

CREATE TABLE log_action_type (
    id              SMALLSERIAL PRIMARY KEY,
    code            VARCHAR(50) NOT NULL UNIQUE,
    name            VARCHAR(255) NOT NULL
);

CREATE TABLE forum_event_log (
    id              BIGSERIAL PRIMARY KEY,
    event_time      TIMESTAMP NOT NULL,
    user_id         BIGINT NULL REFERENCES forum_user(id),
    visitor_id      BIGINT NOT NULL REFERENCES visitor(id),
    session_id      BIGINT NULL REFERENCES forum_session(id),
    action_type_id  SMALLINT NOT NULL REFERENCES log_action_type(id),
    entity_type     VARCHAR(50) NULL,
    entity_id       BIGINT NULL,
    description     TEXT NOT NULL,
    is_success      BOOLEAN NOT NULL,
    error_message   TEXT NULL,
    CONSTRAINT fk_event_session_identity
        FOREIGN KEY (session_id, user_id, visitor_id)
        REFERENCES forum_session(id, user_id, visitor_id),
    CONSTRAINT chk_event_result
        CHECK (
            (is_success = TRUE AND error_message IS NULL)
            OR
            (is_success = FALSE AND error_message IS NOT NULL)
        ),
    CONSTRAINT chk_entity_type
        CHECK (
            entity_type IS NULL
            OR entity_type IN ('visitor', 'user', 'session', 'topic', 'message')
        )
);

CREATE INDEX idx_forum_event_log_event_time
    ON forum_event_log(event_time);

CREATE INDEX idx_forum_event_log_action_type_id
    ON forum_event_log(action_type_id);

CREATE INDEX idx_forum_event_log_user_id
    ON forum_event_log(user_id);

CREATE INDEX idx_forum_event_log_visitor_id
    ON forum_event_log(visitor_id);

CREATE INDEX idx_forum_event_log_session_id
    ON forum_event_log(session_id);

CREATE INDEX idx_forum_message_created_at
    ON forum_message(created_at);

CREATE INDEX idx_forum_topic_created_at
    ON forum_topic(created_at);

CREATE INDEX idx_forum_topic_deleted_at
    ON forum_topic(deleted_at);

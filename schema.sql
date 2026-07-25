-- ============================================================
-- The Parbhani Zilha Sahakari Bank Ltd. — CBS Tracker
-- MySQL schema
-- ============================================================

CREATE DATABASE IF NOT EXISTS cbs_tracker CHARACTER SET utf8mb4;
USE cbs_tracker;

-- ---------------------------------------------------------
-- Users (CBS team + Vendor team, role based)
-- ---------------------------------------------------------
CREATE TABLE users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    full_name       VARCHAR(150) NOT NULL,
    phone_number    VARCHAR(20)  NOT NULL,
    email           VARCHAR(150) UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    role            ENUM('CBS_ADMIN', 'CBS_USER', 'VENDOR_ADMIN', 'VENDOR_DEVELOPER') NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------
-- Tickets (bugs / requirements)
-- ---------------------------------------------------------
CREATE TABLE tickets (
    id                  INT AUTO_INCREMENT PRIMARY KEY,
    ticket_code         VARCHAR(20) NOT NULL UNIQUE,          -- e.g. PZB-0142
    title               VARCHAR(255) NOT NULL,
    description         TEXT,
    category            ENUM('Bug', 'New Requirement', 'Enhancement') NOT NULL,
    priority            ENUM('Low', 'Medium', 'High', 'Critical') NOT NULL DEFAULT 'Medium',
    status              ENUM('Unsolved', 'In Progress', 'Solved', 'On Hold') NOT NULL DEFAULT 'Unsolved',

    added_by_user_id    INT NOT NULL,
    added_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    assigned_developer_id  INT NULL,
    estimated_days      INT NULL,
    expected_delivery_date DATE NULL,
    resolved_at          DATETIME NULL,

    remarks             TEXT,
    updated_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (added_by_user_id) REFERENCES users(id),
    FOREIGN KEY (assigned_developer_id) REFERENCES users(id),

    INDEX idx_added_at (added_at),
    INDEX idx_status (status),
    INDEX idx_priority (priority),
    INDEX idx_assigned_dev (assigned_developer_id)
);

-- ---------------------------------------------------------
-- Status / change history (audit trail)
-- ---------------------------------------------------------
CREATE TABLE ticket_history (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id       INT NOT NULL,
    changed_by_user_id INT NOT NULL,
    field_changed   VARCHAR(50) NOT NULL,       -- e.g. 'status', 'assigned_developer_id'
    old_value       VARCHAR(255),
    new_value       VARCHAR(255),
    changed_at      DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by_user_id) REFERENCES users(id),
    INDEX idx_ticket (ticket_id)
);

-- ---------------------------------------------------------
-- WhatsApp notification log
-- ---------------------------------------------------------
CREATE TABLE notification_log (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    ticket_id       INT NOT NULL,
    event_type      ENUM('CREATED', 'STATUS_CHANGED', 'DEVELOPER_ASSIGNED', 'OVERDUE_ALERT') NOT NULL,
    recipient_phone VARCHAR(20) NOT NULL,
    message_body    TEXT NOT NULL,
    whatsapp_message_id VARCHAR(100),
    delivery_status ENUM('PENDING', 'SENT', 'FAILED') DEFAULT 'PENDING',
    error_message   TEXT,
    sent_at         DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE
);

-- ---------------------------------------------------------
-- Vendor WhatsApp recipients (group members to notify)
-- ---------------------------------------------------------
CREATE TABLE notification_recipients (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    user_id         INT NOT NULL,
    whatsapp_number VARCHAR(20) NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

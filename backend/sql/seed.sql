-- Demo user: demo@tracker.local / password123
INSERT INTO users (id, email, password_hash, full_name, role, timezone)
VALUES (
    '11111111-1111-1111-1111-111111111111',
    'demo@tracker.local',
    'pbkdf2_sha256$200000$a1b2c3d4e5f60718293a4b5c6d7e8f90$4f95e07dadbb2b584ac863acb53af93dc4a449e3fb203477302b3d787ad8f74c',
    'Demo Contractor',
    'admin',
    'UTC'
)
ON CONFLICT (email) DO NOTHING;

-- Demo projects
INSERT INTO projects (id, name, client_name, hourly_rate, is_active)
VALUES
    ('22222222-2222-2222-2222-222222222221', 'Core Platform Development', 'Internal', 45.00, TRUE),
    ('22222222-2222-2222-2222-222222222222', 'Client Analytics Portal', 'Acme Corp', 60.00, TRUE)
ON CONFLICT (id) DO NOTHING;

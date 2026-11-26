-- Mnfz Desktop waitlist (same fields as waitlist.jsonl in the Python app).
CREATE TABLE IF NOT EXISTS waitlist (
	email      TEXT PRIMARY KEY,
	name       TEXT NOT NULL,
	product    TEXT NOT NULL DEFAULT 'mnfz-desktop',
	created_at REAL NOT NULL
);

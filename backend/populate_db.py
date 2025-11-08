import sqlite3
import random
import string

def random_string(length=6):
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=length))

def unique_pan(index):
    return f"PAN{index:04d}{random.choice(string.ascii_uppercase)}"

def unique_uid(index):
    return f"UID{index:06d}"

def unique_email(index):
    return f"user{index}{random_string(2).lower()}@example.com"

def unique_company(index):
    return f"Company_{random_string(3)}"

def unique_gst(index):
    return f"GST{index:04d}{random_string(2)}"

# Connect / Create DB
conn = sqlite3.connect('suppliers.db')
cur = conn.cursor()

# Drop old table if exists (optional for clean testing)
cur.execute("DROP TABLE IF EXISTS suppliers")

# Create the new table schema
cur.execute('''CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT,
    pan_id TEXT,
    uid_number TEXT,
    gst_invoice TEXT,
    company_name TEXT,
    email TEXT,
    status TEXT DEFAULT 'pending'
)''')

# Populate 50 dummy suppliers
for i in range(1, 51):
    username = f"Name_{random_string(4)}"
    pan_id = unique_pan(i)
    uid_number = unique_uid(i)
    gst_invoice = unique_gst(i)
    company_name = unique_company(i)
    email = unique_email(i)

    cur.execute(
        "INSERT INTO suppliers (username, pan_id, uid_number, gst_invoice, company_name, email, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (username, pan_id, uid_number, gst_invoice, company_name, email, "pending")
    )

conn.commit()
conn.close()
print("Inserted 50 uniquely generated suppliers with UID, PAN, GST, and email.")

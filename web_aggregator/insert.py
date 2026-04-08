import sqlite3

db = sqlite3.connect("database.db")

db.execute("INSERT INTO sources (name, url) VALUES ('TechNews','https://tech.com')")
db.execute("INSERT INTO articles (title, category, source, date) VALUES ('AI 2026','Tech','TechNews','2026-01-10')")
db.execute("INSERT INTO comments (user, article, comment, date) VALUES ('Rahul','AI 2026','Nice!','2026-01-15')")
db.execute(
    "INSERT INTO feedback (user, message, date) VALUES (?, ?, datetime('now'))",
    (session["user"], message)
)

db.commit()
db.close()

print("Data inserted successfully!")
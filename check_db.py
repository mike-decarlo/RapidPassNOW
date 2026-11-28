import sqlite3

def check_db():
    try:
        conn = sqlite3.connect('rapidpass.db')
        cursor = conn.cursor()
        cursor.execute("SELECT count(*) FROM stations")
        count = cursor.fetchone()[0]
        print(f"Total stations: {count}")
        
        cursor.execute("SELECT * FROM stations LIMIT 5")
        rows = cursor.fetchall()
        for row in rows:
            print(row)
        
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_db()

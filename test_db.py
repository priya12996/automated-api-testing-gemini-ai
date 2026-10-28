from db import get_connection

connection = get_connection()

if connection:
    print("MariaDB connected successfully!")

    cursor = connection.cursor()
    cursor.execute("SHOW TABLES")

    for table in cursor.fetchall():
        print(table[0])

    cursor.close()
    connection.close()
else:
    print("Database connection failed.")
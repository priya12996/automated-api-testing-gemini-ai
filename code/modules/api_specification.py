
from db import get_connection


def create_specification(name, description, base_url, schema_text):
    connection = get_connection()

    if connection is None:
        return False

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO api_specification
            (name, description, base_url, schema_text)
            VALUES (%s, %s, %s, %s)
        """

        values = (name, description, base_url, schema_text)
        cursor.execute(query, values)
        connection.commit()

        spec_id = cursor.lastrowid
        print(f"Specification saved successfully. ID: {spec_id}")
        return spec_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving specification: {error}")
        return None

    finally:
        cursor.close()
        connection.close()


def get_specifications():
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("""
            SELECT spec_id, name, description, base_url,
                   schema_text, created_at
            FROM api_specification
            ORDER BY spec_id DESC
        """)

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching specifications: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

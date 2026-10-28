
from db import get_connection
def save_authentication(spec_id, auth_type, auth_config):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO api_authentication
            (spec_id, auth_type, auth_config)
            VALUES (%s, %s, %s)
        """

        cursor.execute(query, (spec_id, auth_type, auth_config))
        connection.commit()

        auth_id = cursor.lastrowid
        print(f"Authentication saved successfully. ID: {auth_id}")
        return auth_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving authentication: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_authentication(spec_id=None):
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        if spec_id is not None:
            cursor.execute(
                """
                SELECT * FROM api_authentication
                WHERE spec_id = %s
                ORDER BY auth_id DESC
                """,
                (spec_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM api_authentication ORDER BY auth_id DESC"
            )

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching authentication: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

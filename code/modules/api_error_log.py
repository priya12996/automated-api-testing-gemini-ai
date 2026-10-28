
from db import get_connection


def save_api_error(
    run_id,
    error_type,
    error_message,
    endpoint=None,
    http_status_code=None
):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO api_error_log
            (run_id, error_type, error_message, endpoint, http_status_code)
            VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            run_id,
            error_type,
            error_message,
            endpoint,
            http_status_code
        )

        cursor.execute(query, values)
        connection.commit()

        error_id = cursor.lastrowid
        print(f"API error saved successfully. ID: {error_id}")
        return error_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving API error: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_api_errors(run_id=None):
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        if run_id is not None:
            cursor.execute(
                """
                SELECT * FROM api_error_log
                WHERE run_id = %s
                ORDER BY error_id DESC
                """,
                (run_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM api_error_log ORDER BY error_id DESC"
            )

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching API errors: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

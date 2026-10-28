
from db import get_connection


def save_test_result(test_id, actual_status, pass_fail, details):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO test_result
            (test_id, actual_status, pass_fail, details)
            VALUES (%s, %s, %s, %s)
        """

        values = (test_id, actual_status, pass_fail, details)

        cursor.execute(query, values)
        connection.commit()

        result_id = cursor.lastrowid
        print(f"Test result saved successfully. ID: {result_id}")
        return result_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving test result: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_test_results(test_id=None):
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        if test_id is not None:
            cursor.execute(
                """
                SELECT * FROM test_result
                WHERE test_id = %s
                ORDER BY result_id DESC
                """,
                (test_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM test_result ORDER BY result_id DESC"
            )

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching test results: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

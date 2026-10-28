
from db import get_connection


def create_test_case(
    run_id, test_name, method, endpoint, test_data, expected_result
):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()
        query = """
            INSERT INTO test_case
            (run_id, test_name, method, endpoint, test_data, expected_result)
            VALUES (%s, %s, %s, %s, %s, %s)
        """

        cursor.execute(query, (
            run_id, test_name, method, endpoint,
            test_data, expected_result
        ))
        connection.commit()

        test_id = cursor.lastrowid
        print(f"Test case saved successfully. ID: {test_id}")
        return test_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving test case: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_test_cases(run_id=None):
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        if run_id is not None:
            cursor.execute(
                "SELECT * FROM test_case WHERE run_id = %s ORDER BY test_id DESC",
                (run_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM test_case ORDER BY test_id DESC"
            )

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching test cases: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

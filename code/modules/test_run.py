
from db import get_connection


def create_test_run(spec_id, status="generated"):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO test_run (spec_id, status)
            VALUES (%s, %s)
        """
        cursor.execute(query, (spec_id, status))
        connection.commit()

        run_id = cursor.lastrowid
        print(f"Test run created successfully. ID: {run_id}")
        return run_id

    except Exception as error:
        connection.rollback()
        print(f"Error creating test run: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_test_runs():
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT run_id, spec_id, created_at, status
            FROM test_run
            ORDER BY run_id DESC
        """)

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching test runs: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

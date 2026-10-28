
from db import get_connection


def save_generation_log(
    run_id,
    model_name,
    prompt_summary,
    generation_status="success",
    error_message=None
):
    connection = get_connection()

    if connection is None:
        return None

    cursor = None

    try:
        cursor = connection.cursor()

        query = """
            INSERT INTO ai_generation_log
            (run_id, model_name, prompt_summary, generation_status, error_message)
            VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            run_id,
            model_name,
            prompt_summary,
            generation_status,
            error_message
        )

        cursor.execute(query, values)
        connection.commit()

        log_id = cursor.lastrowid
        print(f"AI generation log saved successfully. ID: {log_id}")
        return log_id

    except Exception as error:
        connection.rollback()
        print(f"Error saving AI generation log: {error}")
        return None

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()


def get_generation_logs(run_id=None):
    connection = get_connection()

    if connection is None:
        return []

    cursor = None

    try:
        cursor = connection.cursor(dictionary=True)

        if run_id is not None:
            cursor.execute(
                """
                SELECT * FROM ai_generation_log
                WHERE run_id = %s
                ORDER BY log_id DESC
                """,
                (run_id,)
            )
        else:
            cursor.execute(
                "SELECT * FROM ai_generation_log ORDER BY log_id DESC"
            )

        return cursor.fetchall()

    except Exception as error:
        print(f"Error fetching AI generation logs: {error}")
        return []

    finally:
        if cursor is not None:
            cursor.close()
        connection.close()

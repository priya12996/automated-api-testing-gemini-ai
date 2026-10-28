# Automated API Testing with Gemini and Functions

## Project Overview

This project uses Google's Gemini AI to generate API test cases automatically and execute them against a local demo API.

## Technologies Used

- Python
- Google Gemini API
- Flask
- HTTP/JSON APIs
- Automated testing
- JSON test reports

## Project Files

| File | Purpose |
|---|---|
| `local_test.py` | Local endpoint for generating test cases using Gemini |
| `demo_api.py` | Demo login API |
| `run_ai_tests.py` | Generates and executes automated tests |
| `api_specification.txt` | Describes the API being tested |
| `test_cases.json` | Stores generated test cases |
| `test_report.json` | Stores test execution results |

## How to Run

1. Install Python 3.11 or a compatible version.
2. Open a terminal in the project folder.
3. Activate the virtual environment:

   ` .venv\Scripts\activate `

4. Start the demo API in one terminal:

   `python demo_api.py`

5. Start the Gemini test-generation server in another terminal. Configure `GEMINI_API_KEY` in that terminal, then run:

   `python local_test.py`

6. In a third terminal, run:

   `python run_ai_tests.py`

## Test Results

The latest recorded run generated 10 test cases using Gemini AI:

- Total tests: 10
- Passed: 10
- Failed: 0
- Errors: 0

The generated test cases and execution report are saved in `test_cases.json` and `test_report.json`.

## Scope and Limitations

This is a local demonstration project. The current demo tests a sample login API; it does not establish that every possible API scenario has been tested. Google Cloud deployment is not included in this local workflow.

## Security

Keep the Gemini API key private. Do not commit API keys or other secrets to source control.

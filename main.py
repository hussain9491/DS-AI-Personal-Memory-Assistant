"""AI Personal Memory Assistant - run the application.

    python main.py

Requires Python 3.10+ and tkinter.  Gemini AI features need GEMINI_API_KEY
in a `.env` file (see `.env.example`); local memories + keyword search work
without it.
"""

from memory_assistant.app import main

if __name__ == "__main__":
    main()

# AI Personal Memory Assistant — Project Agent Instructions

## Project Overview

Build a simple, modern, and intelligent Python application called **AI Personal Memory Assistant**.

The application allows users to save personal notes, important information, ideas, reminders, and memories. Users can search their saved memories using natural language, find relevant information, and ask AI to summarize or explain their stored notes.

This is a Data Structures university project. The primary objective is to demonstrate practical implementation of data structures in a real-world application while integrating AI functionality.

The project must remain simple, beginner-friendly, and easy to explain during a university presentation and viva.

## Main Objectives

- Create a functional AI-powered personal memory assistant.
- Demonstrate practical use of Data Structures.
- Integrate the Gemini API for intelligent text understanding and responses.
- Store all user data locally without using a database.
- Provide a clean and simple user interface.
- Keep the code readable, organized, and beginner-friendly.

## Technology Requirements

- Python as the main programming language.
- Google Gemini API for AI-powered features.
- Python standard libraries wherever possible.
- Google GenAI SDK for Gemini integration.
- JSON files for persistent local data storage.
- Trie, Dictionary, and List as the primary Data Structures.
- Tkinter or another lightweight Python GUI framework for the interface.
- Environment variables using a `.env` file for API key configuration.

Do not use paid APIs or require a database.

## Core Features

### 1. Save Memories
Users can save personal notes, ideas, reminders, and important information.

Each memory should contain:
- Unique ID
- Title
- Content
- Category or tags
- Creation date

### 2. View and Manage Memories
Users can:
- View all saved memories.
- Read individual memories.
- Edit existing memories.
- Delete memories.
- Search memories by title or keyword.

### 3. Intelligent AI Search
Users can search using natural language queries.

Example:

User:
"What did I save about my Python project?"

The system should identify relevant saved memories and use Gemini to understand the query and generate a helpful response based on the retrieved information.

The assistant must not invent information that does not exist in the user's saved memories.

### 4. AI Memory Summarization
Users can ask the assistant to:
- Summarize a memory.
- Summarize multiple related notes.
- Extract important points.
- Find relevant information from saved memories.

### 5. Smart Memory Organization
Organize memories using categories, tags, and searchable keywords.

## Data Structures Implementation

Data Structures must be genuinely implemented and used in the application's logic.

### Trie
Use Trie for efficient prefix-based searching of memory titles and keywords.

Example:
Searching "Py" should find memories containing titles such as "Python Project" and "Python Learning Notes".

### Dictionary / Hash Table
Use a dictionary to store and retrieve memories using their unique IDs.

Example:
memory_id -> memory object

This should provide efficient direct memory lookup.

### List
Use lists to maintain collections of memories, search results, and related notes.

Do not use a database or replace the main Data Structures with database queries.

## AI Integration

Use the Gemini API for:
- Natural language query understanding.
- Answer generation based on retrieved memories.
- Memory summarization.
- Extracting useful keywords from notes when appropriate.

Configure the Gemini API key through a `.env` file.

Example environment variable:

GEMINI_API_KEY=your_api_key_here

Never hardcode the API key inside Python source files.

Handle missing API keys, API errors, and empty search results gracefully.

## Data Storage

Use a local JSON file for persistent memory storage.

The application must:
- Load existing memories when started.
- Save changes automatically.
- Preserve data after the application closes.
- Handle missing or invalid JSON files safely.

No SQL, PostgreSQL, MongoDB, Firebase, Neon, or other database is required.

## User Interface

Create a simple, clean, modern, and user-friendly interface.

The completed application should include:
- A dashboard showing saved memories.
- A field to create new memories.
- A search bar for keywords and natural language queries.
- A section to view search results.
- An AI assistant area for asking questions about saved memories.
- Edit and delete controls.
- Clear feedback for successful operations and errors.

Keep the interface practical and avoid unnecessary complexity.

## Development Instructions

Read this entire `agent.md` before beginning development.

Build the complete working project according to the requirements.

Use your own judgment to choose an appropriate project structure and implementation details.

Do not create unnecessary features, complicated architecture, authentication systems, or database integrations.

Keep the implementation suitable for a beginner-level university Data Structures project.

Ensure all core features work together and that the Data Structures are used meaningfully.

## Final Documentation Requirement

After completing the project, create a file named `project.md`.

The `project.md` file must describe the FINAL COMPLETED PROJECT and its outcome, not a step-by-step development process.

It should include:
- Project title and overview.
- Final application functionality.
- Technologies and libraries used.
- Data Structures implemented and their actual roles.
- AI integration and Gemini API functionality.
- How local JSON storage works.
- Final user experience and interface description.
- Example user interactions.
- Project highlights and limitations.

Write the documentation according to the actual implementation.

Do not describe planned features as completed features.

Do not write development steps, task checklists, or a chronological implementation guide in `project.md`.

## Expected Final Outcome

A fully working, simple, and intelligent AI Personal Memory Assistant that allows users to save, manage, and search personal memories using traditional Data Structures and Gemini-powered natural language understanding.

The project should be easy to run locally, require only a Gemini API key for AI functionality, store data in JSON, and demonstrate the practical value of Data Structures in an AI-related application.

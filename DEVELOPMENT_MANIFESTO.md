# RapidPassNOW Development Manifesto

This document defines the core principles and rules for the Architecture, Engineering, Stewarding, and Deployment (AESD) of the RapidPassNOW project. All work must align with these standards to ensure long-term maintainability, reliability, and scalability.

---

## 🏗️ Architecture (Design for Longevity)

*Goal: Create a system that is easy to understand, change, and scale.*

1.  **Separation of Concerns**:
    *   **Scrapers** are data acquisition tools; they should not know about the database schema.
    *   **Celery Tasks** are orchestrators; they coordinate scrapers and database updates.
    *   **FastAPI** is the communication layer; it should only interact with service/utility layers.
    *   **Database** is the source of truth; logic should not be buried in raw SQL queries but managed through models.
2.  **Statelessness**: The application core should be stateless to allow for easy scaling. Persistent state must reside in the database or a message broker (Redis/Celery).
3.  **Asynchronous-First**: Heavy lifting (scraping, heavy calculations) must be offloaded to background workers to ensure the API remains highly responsive.
4.  **Modular Design**: New features should be implemented as new modules/services rather than expanding existing ones indefinitely.

## 🛠️ Engineering (Code with Precision)

*Goal: Write code that is robust, readable, and verifiable.*

1.  **Type Safety**: Use Python type hints (`typing` module) throughout the codebase. This is mandatory for all new functions and classes.
2.  **Test-Driven Mindset**:
    *   **Unit Tests**: Every core utility and logic function must have unit tests.
    *   **Integration Tests**: Critical paths (API endpoints, Celery task workflows) must have integration tests.
    *   **Coverage**: Aim for high coverage of business logic.
3.  **Error Handling**:
    *   Never use "bare" `except:` blocks. Always catch specific exceptions.
    *   Ensure database transactions are properly rolled back on failure.
    *   Logs should be informative and provide context (e.g., "Scrape failed for station X" instead of just "Error").
4.  **Consistency**: Adhere to PEP 8 standards and follow the established naming conventions in the existing codebase.

## 🌿 Stewarding (Protecting the Project)

*Goal: Maintain the health, documentation, and accessibility of the codebase.*

1.  **Documentation is Code**:
    *   Complex logic must be explained with docstrings.
    *   The `README.md` must be kept up-to-date with any changes to setup or usage.
    *   API documentation (FastAPI `/docs`) is the primary source of truth for the frontend.
2.  **Dependency Management**:
    *   Keep `requirements.txt` (or equivalent) clean and minimal.
    *   Regularly audit dependencies for security vulnerabilities and deprecations.
3.  **Refactoring**: If code becomes difficult to read or test, it is a debt that must be repaid. Refactor proactively, but always accompanied by tests.

## 🚀 Deployment (Reliability in Motion)

*Goal: Ensure seamless, predictable, and safe releases.*

1.  **Environment Parity**: Development, testing, and production environments should be as identical as possible (e.g., using Docker or consistent dependency pinning).
2.  **Automated Validation**: Before any code is considered "done," it must pass the full test suite.
3.  **Graceful Degradation**: The system should be designed to handle failures gracefully (e.g., if the scraper fails, the API should still serve the last known good data).
4.  **Observability**: Ensure that the system provides enough signal (logs, error reporting) to diagnose issues in production without needing to attach a debugger.

---

**"Code is read more often than it is written. Write for the person who will maintain it after you."**

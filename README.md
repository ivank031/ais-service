# AIS Vessel Positions Microservice

This microservice provides vessel position tracking and caching logic around AIS (Automatic Identification System) data.  
It fetches vessel positions from an external AIS API, stores them in a local database (PostgreSQL), and serves cached data to clients with configurable TTL and cooldown.

---

## Features

- **Fetch Latest Vessel Position** - pulls live position data from AIS API (by IMO or MMSI)
- **List Historical Positions** - returns cached position history for one vessel
- **Add Position Manually** - allows manual insertion of a vessel position (for testing or backfilling)
- **Built-in Caching Layer** - configurable TTL (staleness) and cooldown (refresh interval)
- **Supports PostgreSQL or In-Memory Repositories**

---

## Project Structure

```
src/
├── ais/ # AIS API client and schema definitions
│ ├── client.py # HTTP client for AIS API
│ ├── mappers.py
│ └── schemas.py
├── db/ # Database session and connection helpers
│ └── session.py
├── positions/ # Core domain logic
│ ├── repository.py # Data persistence (Postgres & memory)
│ ├── router.py # FastAPI routes
│ ├── schemas.py # Pydantic models
│ └── service.py # Business logic & caching layer
├── main.py # FastAPI application entrypoint
└── docs/db_schema.md # Database schema documentation
```

## Setup and Running the Service

1. Clone the repository
```
git clone https://github.com/<your-username>/ais-service.git
cd ais-service
```

2. Create and activate a virtual environment

Using Python 3.10+ is recommended.

```
python3 -m venv .venv
source .venv/bin/activate # On Linux or macOS
```

# or

```.venv\Scripts\activate # On Windows```

3. Install dependencies

If you’re using Poetry or PDM, use the corresponding tool.
Otherwise, just install from your pyproject.toml (via pip):

```pip install -e .```

This installs your service in “editable” mode, meaning local code changes apply immediately.

4. Configure environment variables

Create a .env file in the project root (optional, but recommended):

# .env
```
AIS_BASE_URL=https://api.marinesia.com/api/v1
AIS_API_KEY=your_api_key_here
POSITIONS_BACKEND=postgres
DATABASE_URL=postgresql://user:password@localhost:5432/aisdb
POSITIONS_TTL_SECONDS=3600
POSITIONS_COOLDOWN_SECONDS=120
```

If you don’t have PostgreSQL running, you can temporarily use the in-memory backend:

```export POSITIONS_BACKEND=memory```

5. Run the service

Start the FastAPI app with uvicorn:

```uvicorn src.main:app --reload```

The --reload flag enables automatic restart when you modify code (great for development).

You’ll see output like:
```
INFO: Started server process [12345]
INFO: Waiting for application startup.
INFO: Application startup complete.
```

Then open your browser at :
```http://127.0.0.1:8000/docs```

6. Verify endpoints

You can test the API directly in Swagger UI or with curl:

```curl "http://127.0.0.1:8000/positions/latest?imo=9273375"```

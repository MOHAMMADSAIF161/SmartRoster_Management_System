# SmartRoster Frontend

React + Vite frontend for generating and viewing a monthly roster.

## Run

1. Place this `Frontend` folder inside your `RosterManagement` project.
2. Open a terminal in `Frontend`.
3. Run `npm install`.
4. Run `npm run dev`.
5. Open the Vite URL, usually `http://localhost:5173`.

The page calls `POST /roster/generate/{year}/{month}` and displays the returned `assignments` and `saved_roster` data.

Default backend URL: `http://127.0.0.1:8000`. To change it, create a `.env` file based on `.env.example`.

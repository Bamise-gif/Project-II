You are handling the deployment of this project to [Target Platform, e.g., Vercel / AWS / DigitalOcean / Docker / Fly.io] for the [staging / production] environment.

Follow this exact sequence and pause for my approval before executing any destructive commands or pushing live:

1. **Pre-Flight Inspection**
   - Inspect the project structure, `package.json` (or equivalent build/dependency files), and existing deployment configs (Dockerfile, CI/CD workflows, platform configs).
   - Check `git status` and the current branch to ensure the working tree is clean and we are on the intended release branch (`[branch-name, e.g., main]`).
   - Verify that all required environment variables are documented (e.g., in `.env.example`) without exposing or committing actual secrets.

2. **Build & Verification**
   - Run the linter, type-checker, and test suite (`[e.g., npm run lint && npm test]`).
   - Run a local production build (`[e.g., npm run build]`) to confirm there are zero compilation or bundling errors.
   - Fix any blocking build or test issues and show me the diff before proceeding.

3. **Deployment Plan & Approval**
   - Summarize the exact deployment steps, commands you will run, and any database migrations or infrastructure changes required.
   - Provide a clear rollback command or procedure in case the release fails.
   - **STOP HERE and ask for my confirmation before running the deployment command.**

4. **Execute & Verify**
   - Once I confirm, run the deployment command (`[e.g., vercel --prod / docker compose up -d --build / fly deploy]`).
   - Run post-deployment health checks (verify HTTP status codes, logs, or key endpoints) to confirm the live app is healthy.

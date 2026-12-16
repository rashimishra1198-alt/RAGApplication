# Existing Playwright framework integration

The separate TypeScript framework was not found in the workspace or the bounded
Documents search. Its configuration, fixture imports, page objects, reporters,
and CI therefore could not be inspected or integrated. **These specs are handoff
files, not a new framework, and have not been run in your framework.**

No Playwright package, configuration, reporter, or alternative runner is created
here. Keep your existing versions, projects, fixture conventions, and reporting.

## Connect it

1. Supply/open the existing automation repository.
2. Move/adapt these two specs into its existing API/UI test folders.
3. Replace the `@playwright/test` import with its established fixture entry point
   where appropriate. Reuse its API request utilities and page objects.
4. Add the following backend to the existing local/CI service setup:

   ```bash
   # From the ReleaseGuard project; deterministic fixtures, no Docker/Ollama required.
   .venv/bin/python -m uvicorn tests.synthetic_server:app --port 8011
   # Separate terminal:
   cd frontend
   API_PROXY_TARGET=http://127.0.0.1:8011 npm run dev -- --port 5174 --strictPort
   ```

5. In the existing framework:

   ```bash
   RELEASEGUARD_API_URL=http://127.0.0.1:8011/api/v1 \
   RELEASEGUARD_UI_URL=http://127.0.0.1:5174 \
   npx playwright test <existing-api-folder>/releaseguard.api.spec.ts \
                       <existing-ui-folder>/releaseguard.ui.spec.ts
   ```

Use one worker or an isolated backend per worker: these are stateful workflows.
The synthetic backend is defined only under `tests/`; it uses in-memory resources
and fixed embeddings/generation for known synthetic refund/avatar scenarios.
It is not included in the production image, is not a model evaluation, and must
never be used for the final demo application.

The real application remains `app.main:app`, with actual local Ollama generation,
embeddings, persistent SQL records, and Qdrant storage. Browser-tool investigation
of that application is reported separately, not as Playwright suite execution.

Use the existing project's request stubbing fixtures to add UI error states.
Backend pytest already checks invalid uploads, failed embedding/analysis,
invalid citations, empty output, and response validation. Authentication tests
must not assert fictitious authentication: this local single-user application
does not yet implement auth/RBAC.

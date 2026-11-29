# FE2-02 Fast-track handoff

Target branch: `feature/fe2-02-ws-client` from `origin/develop`.

This package contains **only new** `frontend/src/socket/*`, `frontend/scripts/test-ws-client.sh`, and `frontend/tests/socketClient.test.cjs` files. It does not change other developers' files or frontend entry points.

1. Extract the package **into your clone's repository root** (`~/projects/42_transcendence`).
2. Run `cd frontend && npm install && npm run build && npm run lint && bash scripts/test-ws-client.sh`.
3. Send test output to ChatGPT before committing.
4. Follow team CONTRIBUTING.md to commit/push and open a PR into `develop` linking issue #41.

Note: The backend WebSocket contract currently exists in BE-05 feature branch; test mocks are independent. The actual browser-to-backend auth integration is not claimed complete.

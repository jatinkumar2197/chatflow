# ChatFlow API

See the [project guide](../README.md) for local startup, deployment settings and integration tests.
The API exposes interactive documentation at /docs and a database check at /health/db.

Send the JWT from registration or login as an Authorization bearer header for HTTP endpoints.
For live events, open /api/ws and send the raw JWT as the first text frame within ten seconds.
Wait for a JSON event with type "ready" before sending chat events. The token never appears in the URL.

The React client uses POST /api/message for confirmed writes, then receives message, message_edited,
message_deleted, delivered, typing, read_receipt and presence events on the WebSocket.
The socket also accepts message events with receiver_id and message fields.
The application stores message history on the server. It uses one in-memory connection manager per process.

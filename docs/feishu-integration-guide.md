# Feishu Integration Guide

Feishu integration is optional. Enable it only when you have a Feishu application configured and the required secrets available.

## Configuration

Set `channels.feishu.enabled` to `true` in `config.yaml`, then provide the app ID, app secret, verification token, and encryption key as required by your Feishu app. Prefer environment variables for secrets.

## Troubleshooting

- Confirm the callback URL reaches the running FastAPI service.
- Check backend logs for signature or verification failures.
- Keep group-message policy explicit so the assistant only responds when intended.

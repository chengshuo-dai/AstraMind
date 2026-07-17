# Skill Panel Debugging Notes

This note records earlier troubleshooting around the skill panel. The current expected behavior is that enabled skills can be loaded, displayed, toggled, and reflected in the chat workflow without blocking the rest of the UI.

Useful checks:

- Confirm `/api/skills` or the corresponding route returns data.
- Inspect browser console errors when cards do not render.
- Verify active skill state is stored and restored consistently.
- Keep empty-state messages and loading states visible when no skills are available.

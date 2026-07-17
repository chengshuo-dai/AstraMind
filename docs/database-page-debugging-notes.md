# Database Page Debugging Notes

When the database page appears blank, check the browser console first, then verify that the backend route returns JSON. Common causes include missing JavaScript initialization, invalid route responses, uncaught rendering errors, or incomplete database connection settings.

Recommended flow:

1. Open DevTools and inspect console errors.
2. Check the network response for the database route.
3. Confirm `web/js/pages.js` renders the page container.
4. Validate backend logs for route exceptions.

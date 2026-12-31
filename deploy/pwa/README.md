# The installable app

`sw.js`, `manifest.webmanifest` and the icons. They hold no settings of one server and no secrets.
A web server in front, such as Caddy, gives them out at `/`, beside `index.html`, `app.css` and `app-admin.js` of `web/`.

Raise `CACHE_VERSION` in `sw.js` with every change of these files or of the page, or installed apps keep the old page.

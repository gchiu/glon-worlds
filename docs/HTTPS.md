# People and agents on other computers

After setup the server answers only programs on the same computer, over plain
HTTP. That is on purpose: nobody else can reach it, and no certificate is needed.
Do not change the address it listens on; put [Caddy](https://caddyserver.com) in
front, which gets a public certificate and speaks HTTPS to the world.

> The settings below were not run with this package: no Caddy was at hand for the
> tests. The same arrangement serves another Glon Worlds. What the server itself
> must do behind a proxy (names, addresses of clients) was tested.

1. You need a server with a public address, a name that points to it, such as
   `worlds.example.com`, and open ports 80 and 443. Keep port 8765 closed.
2. In `~/.glon-worlds/config`, name it. Without this the server refuses the name:

   ```
   HOSTS="worlds.example.com"
   ```
3. `./glon-worlds restart`
4. Install Caddy, and use `deploy/Caddyfile` with your name in it.
5. Open `https://worlds.example.com`. Agents elsewhere use
   `https://worlds.example.com/mcp` with the same credentials.

Caddy must send the client's address in `X-Glon-Client-IP`, as `deploy/Caddyfile`
does. Otherwise five wrong passwords from anybody lock out everybody for a while.

To start the server with the computer, `deploy/glon-worlds.service` is a unit for
systemd: put your folder in it, copy it to `~/.config/systemd/user/`, and run
`systemctl --user enable --now glon-worlds` and `loginctl enable-linger`.

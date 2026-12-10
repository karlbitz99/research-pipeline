# Use the dashboard from your iPhone

Your phone can act as a remote for the dashboard on your Mac. Everything still runs on the
Mac: the research pipeline, your keys, and your saved runs. The phone only shows the pages.
This setup uses [Tailscale](https://tailscale.com), a private network that connects your
own devices. The dashboard is never exposed to the internet.

To run the whole pipeline on the phone instead, see [Research Relay on iPhone](ios.md).

## Security

The dashboard has no login. Anyone who can open it can read your runs and start live
research on your Hugging Face and SerpApi accounts. Keep access limited to your own devices:

- Use `tailscale serve`. **Never use `tailscale funnel`**, which publishes to the internet.
- Don't forward a router port, open a public tunnel, or change the server to listen on
  anything but `127.0.0.1`.
- `tailscale serve` reaches every device in your tailnet that its access rules allow. Keep
  the tailnet to your own devices, or limit access to this Mac in the Tailscale admin
  console. Don't share this Mac with other people's tailnets.
- `--allow-host` accepts one exact name and only its `https://` address. Wildcards are
  refused. Without it, the dashboard refuses every name other than `127.0.0.1` and `localhost`.

## Set it up

You run these steps yourself. Nothing in this project installs Tailscale or changes
system settings.

1. Install Tailscale on the Mac and on the iPhone from
   [tailscale.com/download](https://tailscale.com/download). Sign in to the same account
   on both.
2. On the Mac, publish the dashboard's port to your tailnet over HTTPS:

   ```sh
   tailscale serve --bg 8765
   ```

   The first time, Tailscale may ask you to enable HTTPS certificates for your tailnet.
   Follow the link it prints. The command then prints your Mac's address, for example
   `https://my-mac.tail1234.ts.net/`. `tailscale serve status` shows it again later.
   With `--bg`, this keeps working after a restart, so you only do it once.
3. Start the dashboard and allow that name. Use the name exactly as Tailscale printed it,
   without `https://` or the trailing slash:

   ```sh
   caffeinate -i uv run --env-file .env --no-editable python dashboard/server.py --allow-host my-mac.tail1234.ts.net
   ```

   `caffeinate -i` keeps the Mac from sleeping while the dashboard runs. The server still
   listens only on `127.0.0.1`. It prints a line for each allowed name.
4. On the iPhone, turn Tailscale on and open the address in Safari.
5. To open it like an app, tap **Share**, then **Add to Home Screen**. Keep **Open as Web App**
   on. The **Relay** icon then opens full screen, without Safari's address bar.

To stop sharing, stop the dashboard with **Ctrl+C**. Tailscale then has nothing to forward
to. To remove the Tailscale setting too, run `tailscale serve reset`. This clears every
`tailscale serve` setting on this Mac, not just this one.

If you use another port, give the same number to both commands: `tailscale serve --bg 8766`
and `--port 8766`.

## While you're away from the Mac

- **Long stages keep running on the Mac.** You can lock the phone or close the app during a
  live stage. The work continues, and the dashboard catches up when you open it again.
- **The Mac must stay awake and online.** If it sleeps, the phone can't reach it, and a
  stage that was waiting on a service may fail. Retry it when the Mac is awake again.
  `caffeinate -i` stops idle sleep, but closing a MacBook's lid still puts it to sleep
  unless it's on power with an external display.
- **After the dashboard restarts, reopen the app.** Each start creates a new session, and the
  page asks you to reload. The home-screen app has no reload button. Swipe it away in the app
  switcher, then open it again.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| "This dashboard only accepts its local address or a host allowed with --allow-host." | The name given to `--allow-host` must match the address in Safari exactly. Copy it from `tailscale serve status`. |
| "Cross-origin access is not allowed." or "A same-origin browser request is required." | Open the dashboard at its `https://` tailnet address, not through another site or a plain `http://` address. |
| Safari can't connect | Turn Tailscale on in the iPhone app, and check that the Mac is awake and signed in. |
| Tailscale shows a 502 error | The dashboard isn't running, or it uses a different port from `tailscale serve`. |

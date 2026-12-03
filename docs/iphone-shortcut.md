# RapidPassNOW on an iPhone

A Home Screen icon that shows the best station and starts directions in Google Maps. No
browser or web page is used. The PC must be on, with the server running (see README,
"Starting automatically when the PC boots"). Install the Google Maps app on the iPhone.

## 1. Connect the phone (once)

iOS runs one VPN at a time. If a VPN or VPN-based content filter is on, Tailscale would
replace it, so don't continue. Turning on another VPN later disconnects Tailscale.

1. In the Tailscale admin console, on the DNS page, enable **HTTPS Certificates**. This
   publishes the PC's and network's names in public certificate logs.
2. Install Tailscale on the iPhone and sign in to the same account. Allow the VPN.
3. On the PC, run `tailscale serve --bg 9000`, and note the `https://...ts.net` address.
   Use `serve`, not `funnel`, which would make it public.

## 2. Build the Shortcut

In Shortcuts, tap **+**, name it RapidPassNOW, and turn off **Show in Share Sheet** if on.
Action names can differ slightly between iOS versions.

1. Add **Get Current Location**.
2. Add **Get Contents of URL**. Enter the text below with your own address. For each
   `[...]`, insert the Current Location variable, tap it, and choose that detail.

   `https://YOUR-PC.YOUR-NETWORK.ts.net/shortcut?lat=[Latitude]&lon=[Longitude]`

   Leave the method as GET.
3. Add **Get Dictionary Value**. Get the value for `message` in Contents of URL.
4. Add **If**. Set it to: Dictionary Value (from step 3) *has any value*.
5. Inside the If, add these:
   1. Add **Show Alert**. Title: RapidPassNOW. Message: the Dictionary Value from step 3.
      Keep the Cancel button: Cancel stops here, OK continues to directions.
   2. Add **Get Dictionary Value**. Get the value for `coordinates` in Contents of URL.
   3. Add **If**. Set it to: the `coordinates` Dictionary Value *has any value*. Inside
      it, Add **Show Directions** to that value, by Driving. Tap **Maps** in the action
      and choose **Google Maps**. Don't open a Google Maps web link instead: it can open
      Safari.
6. Under the outer Otherwise, Add **Show Alert** with: RapidPassNOW is not available.
   Check that the PC is on and Tailscale is connected.

Run it once and allow location access and the connection to your address.

## 3. Put it on the Home Screen

In the Shortcut's details, choose **Add to Home Screen**, and pick an icon.

## If it doesn't work

| What you see | What to check |
|---|---|
| Could not connect, or not available | PC on, server running, Tailscale connected on both |
| "Couldn't convert from Text to Dictionary" | The server isn't answering; check as above |
| Directions open in Apple Maps | In Show Directions, tap Maps and choose Google Maps |
| It asks for permission each time | Allow always in the Shortcut's privacy settings |
| A restriction or content message | Leave the restriction on; another connection method is needed |
| "No upcoming RapidPass stations" | Run `python scraper.py` on the PC |

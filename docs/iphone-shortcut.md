# RapidPassNOW on an iPhone

A Home Screen icon that lists today's RapidPass stations, nearest first. Tap one to start
directions to it in Google Maps. No browser or web page is used. The PC must be on, with
the server running (see README, "Starting automatically when the PC boots"). Install the
Google Maps app on the iPhone.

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
Action names can differ slightly between iOS versions. "Contents of URL" below means the
output of step 2.

1. Add **Get Current Location**.
2. Add **Get Contents of URL**. Enter the text below with your own address. For each
   `[...]`, insert the Current Location variable, tap it, and choose that detail.

   `https://YOUR-PC.YOUR-NETWORK.ts.net/shortcut/choices?lat=[Latitude]&lon=[Longitude]`

   Leave the method as GET.
3. Add **If**. Set it to: Contents of URL *contains* `"found"` (with the quotes). If it
   only offers *has any value*, tap Contents of URL and set its type to Text. This keeps
   an error page from a stopped server from causing a "convert from Text to Dictionary"
   error.
4. Inside that If, add the steps below. In each **Get Dictionary Value**, type the key
   (for example `title`) into Key, and pick Contents of URL as the Dictionary. Each one's
   output is called "Dictionary Value"; tap it and **Rename** it as given, so later steps
   can pick the right one. Insert variables with **Select Variable**; typing a name
   gives plain text.
   1. Add **Get Dictionary Value** for `title`. Rename its output **Title**.
   2. Add **If**. Set it to: Title *has any value*. Inside it, add:
      1. Add **Get Dictionary Value** for `choices`. Rename it **Choices**.
      2. Add **Choose from List**, choosing from Choices. Set the prompt to the Title
         variable. Leave Select Multiple off.
      3. Add **Get Dictionary Value** for `coordinates`. Rename it **Coordinates**.
      4. Add **Get Dictionary Value**. For Key pick the *Chosen Item* variable; for
         Dictionary pick Coordinates.
      5. Add **Show Directions** to that value, by Driving. Tap **Maps** in the action
         and choose **Google Maps**. Don't open a Google Maps web link instead: it can
         open Safari.
   3. Under that inner If's Otherwise:
      1. Add **Get Dictionary Value** for `message`. Rename it **Message**.
      2. Add **If**. Set it to: Message *has any value*. Inside it, add **Show Alert**
         with Message. Under its Otherwise, add **Show Alert** with: RapidPassNOW is
         not available. Check that the PC is on and Tailscale is connected. (A stopped
         server can give an empty reply, which gets this far.)
5. Under the outer Otherwise, add **Show Alert** with: RapidPassNOW is not available.
   Check that the PC is on and Tailscale is connected.

The finished Shortcut looks like this:

```
Get Current Location
Get Contents of URL
If Contents of URL contains "found"
    Get Dictionary Value title            → Title
    If Title has any value
        Get Dictionary Value choices      → Choices
        Choose from List Choices (prompt: Title)
        Get Dictionary Value coordinates  → Coordinates
        Get Dictionary Value Chosen Item in Coordinates
        Show Directions (Driving, Google Maps)
    Otherwise
        Get Dictionary Value message      → Message
        If Message has any value
            Show Alert Message
        Otherwise
            Show Alert "RapidPassNOW is not available…"
        End If
    End If
Otherwise
    Show Alert "RapidPassNOW is not available…"
End If
```

Run it once and allow location access and the connection to your address.

The list scrolls if it is long. Tapping a row starts directions; Cancel stops without
opening anything. Distances are straight-line, and a nearer station that opens later
can come before one that is open: each row says which.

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
| "No more RapidPass stations today" | All of today's stations have closed, or none are scheduled |
| Only one line of each row shows | Your iOS shortens long rows; the first line has distance, city and hours |

import type { ResearchReport } from "../research-report.ts";

// The sample research report in English: the same made-up phone as zh-TW.ts, which is the one to change first.
export default {
  device: "Ming's iPhone",
  period: "9:00 pm on 2027/01/04 to 9:00 pm on 01/11",
  read_on: "2027/01/14",
  verdict: { kind: "check", label: "Something to check" },
  blocks: [
    { h: "Conclusion", id: "conclusion" },
    { p: "We went through every connection this phone made through Vessel over the 7 days and found no sign of stalkerware (software that secretly records your location, messages or calls and sends them to someone else) or malware." },
    { p: "One thing needs you to check it: an app on the phone sends data to a company that collects location data about every 30 minutes, through the night as well. The app is not stalkerware, but it may be telling a company other than the app's maker where you have been. “Needs your attention” says how to find which app it is and what you can change." },
    { p: "Other connections that look unusual at first, such as a large upload in the middle of the night or connecting straight to someone else's network during a call, are normal behaviour of the iPhone or apps you installed. Each item starts in plain words, and its “Technical details” at the end give what our reading is based on. You can skip those." },
    { p: "This phone already gets a few things right. Of more than 18,000 connections, only 41 web requests were unencrypted. Every lookup went through Vessel, which blocked ads and trackers more than 6,200 times." },

    { h: "What we could see", id: "coverage" },
    { p: "All times below are Taiwan time." },
    { p: "Of the 168 hours in the 7 days, 132 have connection data. When the phone was not connected to Vessel we saw nothing, in these hours:" },
    { ul: ["01/06, 8 am to noon", "01/09, 2 pm to 10 pm"] },
    { p: "Most likely Vessel was turned off then, or did not reconnect after a restart. Which hours have data is also drawn under “Traffic by hour” in the automatic report." },
    { p: "We can see where the phone connected, when and how much it sent. Most connections are encrypted (locked before they are sent, so only your phone and the other end can open them), so we cannot see your messages or the pages and videos you watch. Nor can we tell which app made each connection: the app names below are worked out from who was contacted and when. Where we could not work it out, we say how you can find the app yourself." },
    { p: "Over this time the phone downloaded 9.8 GB and uploaded 1.2 GB, to 1,140 different destinations. What we checked, and what we found:" },
    {
      table: {
        head: ["Check", "What we looked for", "Result"],
        rows: [
          ["Known stalkerware", "Destinations on the stalkerware and spyware lists", "Nothing found"],
          ["Malicious and suspicious sites", "The malicious site lists and threat intelligence lists", "Vessel blocked 2 lookups, see “Worth knowing”"],
          ["Connections at a steady interval", "A service that connects at fixed times, even when you are not using the phone", "One with no ordinary explanation, see “Needs your attention”"],
          ["Lookups not through Vessel", "Apps looking up addresses themselves, around Vessel's filtering", "Nothing found"],
          ["Uncommon ports", "Ways in other than those of websites and common apps", "A restaurant's QR ordering, see “Normal connections that look unusual”"],
          ["Unencrypted connections", "Connections whose content can be read on the way, and outdated encryption", "A news app, see “Worth knowing”. No outdated encryption"],
          ["Large uploads", "Hours and destinations with a lot uploaded, especially at night", "iCloud's automatic backup, see “Normal connections that look unusual”"],
          ["Local network", "Which devices on the network where the phone was it tried to reach", "An app for casting to a TV, see “Worth knowing”"],
          ["Peer-to-peer and other VPNs", "The phone connecting straight to other people's devices, or through another VPN or proxy", "Two FaceTime calls, see “Normal connections that look unusual”"],
        ],
      },
    },
    { p: "The kinds of monitoring below do not go through the phone's connections, so a network inspection cannot see them. They need a look at the phone's and the accounts' settings:" },
    {
      ul: [
        "Someone who knows your password signing in to your iCloud, Google or messaging account from their own device. The device list at the bottom of Settings > your name shows which devices are signed in to your Apple Account",
        "Sharing settings on your accounts, such as location sharing in Find My and Family Sharing, whose connections look the same as ordinary iCloud sync",
        "Someone picking up your phone and looking",
        "Connections while the phone is not on Vessel, and phone calls and text messages",
      ],
    },

    { h: "Needs your attention", id: "act" },
    {
      item: {
        title: "An app sends data to a location data company every 30 minutes",
        happened: "Over the 7 days the phone connected to the same site about every 30 minutes, 301 times in all, through the night as well, uploading 4.2 MB in total: small pieces of a dozen KB or so each time.",
        means: "The site belongs to a company that collects and sells location data. Such companies give app developers a piece of code (a third-party service), and the app regularly sends the phone's location and device details to the company in return for ad revenue. It is not on the stalkerware lists and the data does not go to a particular person, but it lets a company other than the app's maker know where you have been. It is common in weather, flashlight and free scanner apps. The connections are regular and carry on while you are not using the phone, so an app is most likely getting your location in the background.",
        todo: [
          "Find the app: open App Privacy Report (Settings > Privacy & Security > App Privacy Report), look for `collect.geo-insight.example` under Most Contacted Domains, and tap it to see the apps that contacted it",
          "Then, in Settings > Privacy & Security > Location Services, you can set that app to While Using the App or Never. It then gets your location only while you have it open, or not at all. A weather app set to While Using the App still shows the local weather when you open it, but its widget may stop updating by itself",
          "If you no longer use the app, you can delete it, and these connections stop",
        ],
        tech: "`2027-01-04 21:14` to `2027-01-11 20:47`, 301 HTTPS connections to `collect.geo-insight.example` (made up), median interval 1,803 seconds, 4.2 MB up and 0.3 MB down. The domain is not on the stalkerware, spyware or malicious site lists, nor on Vessel's ad and tracker lists, so it was not blocked.",
      },
    },

    { h: "Normal connections that look unusual", id: "normal" },
    {
      item: {
        title: "A large upload to iCloud at night",
        happened: "In the 20 minutes from 2:10 am on 01/07 the phone uploaded 620 MB, about 200 photos or a few short videos. Early on 01/10 it uploaded another 180 MB.",
        means: "The data went to iCloud storage. While charging, online and not in use, an iPhone uploads photos and backups to iCloud by itself, which is why this often happens at night. The phone was also connected to iCloud's services throughout, which fits an automatic upload.",
        todo: "Nothing to do. If you would rather it did not upload by itself, you can turn off Photos or Backup in Settings > your name > iCloud. New photos are then kept only on this phone, and cannot be recovered from iCloud if the phone is lost or broken.",
        tech: "`2027-01-07 02:10–02:30`, 620 MB up to `us-ore-00001.s3.dualstack.us-west-2.amazonaws.com`, and `2027-01-10 01:40–03:05`, 180 MB up to hosts of the same kind. `gateway.icloud.com` had 52 connections in the same hours. iCloud keeps files on Amazon's cloud (AWS), and host names in the region-number form are iCloud's storage.",
      },
    },
    {
      item: {
        title: "Connecting straight to the other side's network during two calls",
        happened: "At 8:12 pm on 01/05 and 9:40 pm on 01/08 the phone connected straight to an ordinary network in Taiwan, for a dozen minutes or so each time.",
        means: "Ordinarily the phone connects to a computer (a server) run by the company providing the service. For video and voice calls, to keep sound and picture smooth, the phone tries to connect straight to the other person's phone instead, called a peer-to-peer connection. The times and the way it connected both fit FaceTime calls, to the other person's Chunghwa Telecom network. During the call they see Vessel's address, not your real one.",
        todo: "Nothing to do.",
        tech: "UDP to two HiNet addresses, alongside Apple's call relays at `17.188.0.0/16`, ports 3478–3497. The addresses belong to the other person on the call and are not listed in the report.",
      },
    },
    {
      item: {
        title: "Ordering by QR code",
        happened: "At 12:20 pm on 01/08 the phone connected 9 times to an uncommon port (the number of a service's way in on a computer; websites usually use 443).",
        means: "It was a restaurant's QR ordering system, over an encrypted connection: ordinary ordering.",
        todo: "Nothing to do.",
        tech: "Port 9080 of `order.restaurant.example` (made up), 9 TLS 1.2 connections.",
      },
    },

    { h: "Services reporting in the background", id: "background" },
    { p: "Many apps include code from other companies (third-party services) to count use, report crashes or prevent fraud. These may connect while the app is not open (in the background). They are not malware, but they send details of the device to companies other than the app's maker." },
    {
      ul: [
        "**Facebook's analytics**: 1,320 connections in the 7 days. Besides Facebook and Instagram themselves, many shopping and game apps include it, to count the installs and purchases their ads bring. It also connected in hours you were not using Facebook, so other apps most likely include it. To see which, look for `graph.facebook.com` in App Privacy Report. Turning off Allow Apps to Request to Track in Settings > Privacy & Security > Tracking stops apps from using the advertising identifier to link what you do across apps, but this service still connects",
        "**A device recognition service**: a service that recognises devices to stop accounts being taken over, 210 connections, most likely in a shopping app. The app uses it to check that it is really you signing in, and the connections stop only when the app is deleted",
        "**Google's Firebase**: a service apps use to count use, 860 connections, most of them blocked by Vessel",
      ],
    },
    { p: "Also blocked by Vessel and never sent: Google's ads (doubleclick), two crash reporting services (Sentry) and a game app's ad service." },
    { p: "**Technical details**: `graph.facebook.com` (1,320 times, `2027-01-04 21:03` to `2027-01-11 20:58`), `device-check.example` (made up, 210 times), `app-measurement.com` and `firebaselogging-pa.googleapis.com` (860 times, 812 of them blocked). Other blocked domains: `googleads.g.doubleclick.net`, `*.ingest.sentry.io` (two projects), `ads.game.example` (made up)." },

    { h: "Worth knowing", id: "notes" },
    {
      item: {
        title: "Unencrypted requests from a news app",
        happened: "A news app downloaded news photos without encryption, 36 times in the 7 days.",
        means: "With an unencrypted request, people on the network can see what is sent, such as which story's photos you are looking at. It held only public news photos, nothing of your account or personal details. On public Wi-Fi in a hotel or café, people on the same network could see it.",
        todo: "Not necessarily anything. If it bothers you, you can use the news site's web version or another news app.",
        tech: "Plain HTTP requests to `img.news.example` (made up) for `/photo/2027/01/*.jpg`, User-Agent `NewsApp/5.2 CFNetwork`, answered with 200.",
      },
    },
    {
      item: {
        title: "An app keeps looking for a TV on the local network",
        happened: "The phone kept trying to reach the internal network where it was (the local network, such as your home Wi-Fi and router), 58 times in the 7 days, all blocked by Vessel.",
        means: "It happened mostly in the evening, on ports TVs and casting devices use, so most likely YouTube or a TV remote app was looking for the TV at home. While on Vessel the phone cannot reach the local network, so none of it worked: to cast to the TV, pause Vessel first.",
        todo: "Nothing to do. Settings > Privacy & Security > Local Network shows which apps can look for devices on the local network. Turn off the ones you do not need and they can no longer find your TV or other devices; turn them on again when you need them.",
        tech: "`192.168.1.23:8008` (Chromecast's port) 41 times and `192.168.1.23:8009` 17 times, between 19:00 and 23:30 from `2027-01-04` to `2027-01-10`.",
      },
    },
    {
      item: {
        title: "Two suspicious sites blocked",
        happened: "At 10:31 pm on 01/06 the phone looked up two addresses on the malicious site lists. Vessel blocked both and no connection was made.",
        means: "Both came up in the same second, while the phone was opening a shopping deals page, so most likely an ad on the page redirected to a scam site and Vessel blocked it. It happened once and was never looked up again: nothing on the phone keeps connecting there.",
        todo: "Nothing to do. When a page pops up saying you have won something, or that your account has a problem and you must sign in, do not enter your password.",
        tech: "`2027-01-06 22:31:07`, lookups of `prize-claim.example` (made up) and `cdn.prize-claim.example` (made up), both on HaGeZi's malicious site list, answered as blocked by Vessel, with no connection after. In the 5 seconds before, the phone connected to `deals.shopping.example` (made up).",
      },
    },

    { h: "Services reached", id: "services" },
    { p: "The services this phone reached, those with the most traffic first. A service is told from its domain: reaching one does not mean its app is installed. It may have been its website in a browser, or a feature of it built into another app. This sample lists only some of them." },
    {
      table: {
        head: ["Service", "Down", "Up", "Connections", "What it is based on"],
        rows: [
          ["YouTube (video)", "5.1 GB", "52 MB", "2,140, in 38 hours over 7 days", "`googlevideo.com`, `ytimg.com`. Other apps and websites connect here too"],
          ["Instagram (social)", "2.3 GB", "18 MB", "1,860, in 45 hours over 7 days", "`cdninstagram.com`, `instagram.com`. Other apps and websites connect here too"],
          ["iCloud storage (inferred)", "6 MB", "800 MB", "96, in 9 hours over 6 days", "`us-ore-00001.s3.dualstack.us-west-2.amazonaws.com`. Many services share Amazon's hosts; a name in the “region-number” form suggests iCloud"],
          ["App Store (phone and computer systems)", "640 MB", "4 MB", "310, in 22 hours over 7 days", "`iosapps.itunes.apple.com`"],
          ["LINE (messaging)", "210 MB", "64 MB", "1,420, in 96 hours over 7 days", "`line-scdn.net`, `line-apps.com`"],
        ],
      },
    },
    { p: "Another 2 domains have not been traced to a service yet, and are listed as they are:" },
    {
      table: {
        head: ["Domain", "Down", "Up", "Connections"],
        rows: [
          ["`shop-images.example` (made up)", "38 MB", "900 KB", "120, in 4 hours over 3 days"],
          ["`menu-api.example` (made up)", "2.1 MB", "140 KB", "18, in 1 hour on 1 day"],
        ],
      },
    },
  ],
} satisfies ResearchReport;

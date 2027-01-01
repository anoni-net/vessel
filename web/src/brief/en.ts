import type { Brief } from "../brief.ts";

export default {
  first: {
    kicker: "Vessel device inspection",
    title: "A first step when a device is in doubt",
    lead: "Someone who suspects a device is being watched, and is not sure it needs a forensic examination, can start with Vessel. It is the VPN run by the anoni.net community, and it analyses one device's connections for up to 7 days to help its owner decide what to do next.",
    steps: [
      ["Self-check", "The person checks sign-ins to their accounts and the phone's settings"],
      ["First inspection", "Vessel analyses the connections, with no device to hand over and no technical knowledge needed"],
      ["Device forensics", "A specialist organisation examines the device itself and helps with what follows"],
    ],
    foot: "The documentation of MVT, a forensic tool, says it is not intended for end-user self-assessment. Checked on 2026-12-23.",
  },
  situations: {
    title: "When an inspection suits, and when it does not",
    lead: "It suits when nobody knows yet whether anything is wrong, and there is nowhere else to ask first.",
    cards: [
      ["Suspected stalkerware", "Stalkerware mostly sends data back at intervals, and the public lists of it are fairly complete, so its connections are easier to find."],
      ["Suspicious links and apps", "Someone opened a link from an unknown sender or installed an app from an unknown source, and is not sure it calls for forensics."],
      ["Regular checks in a group", "Many devices at once, each inspected in its owner's hands, with none to collect."],
      ["Before and after a trip or event", "One inspection before leaving and one on return, to compare the two reports."],
    ],
    not: {
      title: "Situations it does not suit",
      items: [
        ["Clear signs of compromise", "After an attack warning from Apple or Google, or when evidence matters, go straight to forensics and leave the device as it is."],
        ["A phone someone else can use", "They could see the VPN and the report. Where safety is at stake, contact a support organisation from another device first."],
        ["Monitoring that bypasses the phone", "Leaked passwords, location sharing and trackers are found in accounts and settings."],
        ["A device that cannot stay connected", "One that needs another VPN, or that an employer manages, gives too little data to judge."],
      ],
    },
  },
  process: {
    title: "Seven days of inspection",
    lead: "The device needs AmneziaWG installed and stays connected to Vessel. There is no inspection software to install.",
    path: [
      ["The device", "Its owner agrees, confirms on the device, and uses it as usual for up to 7 days"],
      ["Vessel node", "Copies this device's connections, sends them on and keeps nothing"],
      ["Analysis host", "Compares them with threat lists, makes the automatic report and deletes the packets"],
      ["The portal", "Keeps only encrypted reports and deletes them when their time is up"],
      ["Owner's browser", "Opens the report with the owner's own key, to download"],
    ],
    research: ["Research review", "Only for a research inspection. The packets kept encrypted are opened with a private key for human review, to work out which app connections likely came from, find what no list has, and write the research report"],
    notes: ["The confirmation link opens only on that device, so nobody can start an inspection from elsewhere.", "An inspection can be ended at any time. Ending a research inspection early deletes the packets at once."],
  },
  access: {
    title: "What is kept and who can read it",
    lead: "The report stays with its owner, who decides whether to give it to anyone. Vessel tells no organisation who has had an inspection.",
    head: ["Where", "What is kept", "Who can read it", "When it is deleted"],
    rows: [
      ["Vessel node", "Nothing, handled in memory only", "Nobody", "Sent on as soon as it is copied"],
      ["Analysis host", "Totals and the sites connected to; for a research inspection, encrypted packets and connection logs", "An ordinary inspection is analysed by software; research data cannot be opened here", "Packets once analysed; totals and sites when the inspection ends; research data 30 days after the end"],
      ["Research review", "The opened copy of a research inspection, kept off every host", "Vessel, by human review with Claude (through Anthropic's API) to organise it, unless the owner chose otherwise", "Once the research report is on the site"],
      ["The portal", "Encrypted reports", "Only the owner, with their own key", "7 days after an ordinary inspection ends, 30 after a research one"],
    ],
    foot: "Packets of an ordinary inspection are kept for about 20 minutes at most, or 24 hours when they cannot be analysed. On connections without encryption, what is sent at the start could be read by Vessel. A group's leaders get an encrypted summary with only the verdict and its categories.",
  },
  limits: {
    title: "What is checked, and the limits",
    lead: "A report says whether the connections show anything suspicious. It cannot prove whether a device was compromised.",
    lists: [
      { title: "Public threat lists", items: ["Spyware: the indicators collected by MVT", "Stalkerware: the French association Echap's list", "Malicious sites and threat intelligence: HaGeZi and DNSBunker", "In a research inspection, published reports on BADBAZAAR and MOONSHINE"] },
      { title: "How the connections behave", items: ["Connecting to the same place at a steady interval", "Lookups made around the VPN", "Names that look made up by a program", "Uncommon ports and outdated encryption", "Services and sites reached, and tracking companies"] },
      { title: "What needs device forensics", items: ["Apps, files and settings on the device", "What is inside encrypted connections", "Spyware not on any list yet", "Anything done while Vessel is off"] },
    ],
    foot: "A match with a list can be a false alarm. Nothing found means only that no known sign appeared during the inspection.",
  },
  sample: {
    title: "A sample from a research report",
    lead: "Each finding is explained in plain words first and in technical detail last, where a specialist can pick it up.",
    item: "An app sends data to a stalkerware server every 15 minutes",
    rows: [
      ["What happened", "Over 5 days the phone connected to the same server about every 15 minutes, 470 times in all, through the night too, and uploaded 38 MB."],
      ["What it means", "The server is on a list of known stalkerware. Lists can be wrong, but the steady interval and the connections through the night both fit stalkerware."],
      ["Before you act", "Once the app is removed, whoever installed it stops getting data and may realise it was found. Take screenshots of the app's name and permissions, then talk to someone you trust."],
      ["What you can do", "Search for this domain in the App Privacy Report to find the app, then check the phone for profiles you do not recognise."],
      ["Technical details", "`upload.monitor.example`, 470 HTTPS connections, a median interval of 901 seconds, 38.2 MB uploaded."],
    ],
    foot: "The sample is made up and the domain does not exist.",
    link: "Another sample report, in full",
  },
  progress: {
    title: "The community and where things stand",
    lead: "anoni.net is a volunteer community that promotes open-source tools such as Tor, Tails and OONI, and runs Tor relays. Vessel is the VPN it runs, with nodes in Taipei, Tokyo and Singapore. Its code is public under the MIT licence.",
    rows: [
      ["Available", "Ordinary inspections, since November 2026. Groups can ask for accounts, and leaders ask members to inspect a device"],
      ["In a pilot", "Research inspections, since December 2026, with limited places and an account at least 14 days old"],
      ["In development", "Matching connections to apps with the iPhone's App Privacy Report"],
    ],
    ongoing: { title: "Work in progress", items: ["Finding organisations that can take over with device forensics", "Adjusting how research reports are written as the pilot goes on", "A way to find the app behind a connection on Android"] },
  },
  next: {
    title: "From an inspection to forensics",
    lead: "Vessel passes no reports on. The device's owner decides whether to contact a specialist organisation.",
    steps: [
      ["First inspection", "Vessel makes the report, with the suspicious signs and technical details"],
      ["The owner's decision", "The owner downloads the report and contacts an organisation themselves"],
      ["Device forensics", "The organisation reviews the report, examines the device and helps with what follows"],
    ],
    ask: "What we would like to ask",
    asks: [
      ["Taking a case", "Who you help, in which languages, and how soon you reply"],
      ["What you need", "The fields in a report, whether you need the original packets, and for how long"],
      ["When to refer", "Which signs call for forensics, and which can wait"],
      ["Before forensics", "What the owner should avoid doing, so as not to affect the examination"],
    ],
    contact: "Contact",
    method: "How device inspection works",
  },
} satisfies Brief;

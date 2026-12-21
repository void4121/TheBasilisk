# Breach & ransomware intel
Is an organization listed as a ransomware / extortion victim? Uses the free, keyless APIs of **ransomware.live**
and **RansomLook** (CC BY 4.0). Results are shown on **Case → Breaches** (with HIBP breaches from Passive intel).

| Transform | Input → output |
|---|---|
| `ransomware_claims` | domain / company → breach (`kind: ransomware claim`, victim, group, dates, country, sector, `match`, tracker links) → threat_actor |
| `group_profile` | threat_actor → description, first seen, aliases, RaaS, public references |

`match`: **domain** (the post names the domain) > **exact** (post title = the organization's name) > **name**
(the name appears in a longer title: check it). Rate the link in the dossier / Breaches page.

Never stored: leak-site addresses, post texts (they carry archive passwords), magnet links, leak-page
screenshots, contact channels, leaked data. Settings: turn either tracker off, or drop name-only matches.
Other trackers (Breach House, eCrime.ch, CTI.FYI, Halcyon, ...) are in the Breaches page's launcher: they open in
your browser with the search word copied.

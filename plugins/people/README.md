# People OSINT
Usernames, email addresses, phone numbers and people. Install the programs from **Profile → Tools & installs**;
keys/options in **Plugins & API keys → People OSINT**. All transforms are passive towards the person: they query
third-party sites (social networks, search engines, Gravatar, HIBP), never a target's own systems.

| Transform | Input → output | Needs |
|---|---|---|
| `maigret` | username → account (+ person, url, location, username from profile data) | maigret (pipx) |
| `sherlock` | username → account | sherlock (apt) |
| `holehe` | email → account (`site: email`, `recovery_hint` attr) | holehe (pipx) |
| `email_profile` | email → username, domain, Gravatar person/location/accounts | - (keyless) |
| `hibp_email` | email → breach | HIBP API key (paid) |
| `harvester` | domain → email, person, host, ip, url | theHarvester (apt) |
| `phone_info` | phone → country (offline), + carrier/line type with phoneinfoga | phoneinfoga optional |
| `person_usernames` | person → username guesses (janedoe, jane.doe, jdoe...) | - (offline) |

New entity types: `account` (an online account; value = profile URL or `site: owner`), `breach`.
Raw output: `<data>/plugins/people/<tool>/case_<id>/`. Tested with fake programs (`apps/api/tests/fixtures/fakebin`);
the real tools' output formats change between versions, so the parsers (`backend/parse.py`) accept several shapes.
